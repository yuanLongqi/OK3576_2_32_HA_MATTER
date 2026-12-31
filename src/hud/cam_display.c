
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <time.h>
#include <sys/ipc.h>
#include <sys/shm.h>
#include <sys/time.h>
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/extensions/XShm.h>
#include <X11/extensions/shape.h>
#include <X11/extensions/Xvlib.h>
#include <rga/rga.h>
#include <rga/im2d.h>

#ifndef F_SETPIPE_SZ
#define F_SETPIPE_SZ 1031
#endif
#ifndef XV_FOURCC_NV12
#define XV_FOURCC_NV12 0x3231564e /* 'NV12' */
#endif

static inline int cl(int v) { return v < 0 ? 0 : (v > 255 ? 255 : v); }

/* 预热帧数：RKISP 开流后 AE/AWB 约 5~30 帧收敛，期间不显示窗口，
   避免首次上电/刚进预览时看到发暗或偏色画面。 */
#define WARMUP_FRAMES 30

/* 暗部抬升（gamma~0.78 的整点近似）：AE 为保高光时暗背景被压到 Y≈20，
   这里 0..48 提升 1.5x，高光 235 保持不变，与亮白 HUD 卡片协调且不改动原厂 ISP/IQ/3A。 */
static unsigned char ylut[256];
static int ylut_ready = 0;

static void build_lut(void) {
    if (ylut_ready) return;
    for (int i = 0; i < 256; i++) {
        int t = i - 16;
        if (t < 0) t = 0;
        if (t > 219) t = 219;
        int v = (t < 48) ? (t * 72) / 48 : (72 + ((t - 48) * 147) / 171);
        ylut[i] = (unsigned char)cl(v + 16);
    }
    ylut_ready = 1;
}

/* 三级显示链路（按优先级自动探测，失败自动降级）：
   1) Xv/GPU：NV12 直送 Xorg glamor textured video，缩放+YUV→RGB 全在 Mali GPU；
   2) RGA：Rockchip 2D 硬件引擎做 NV12→BGRA + 缩放，CPU 只写 SHM；
   3) CPU：软件 3x3 盒式降采样 + YUV→RGB（旧路径，兜底保证可用性）。 */

/* CPU 兜底：与旧逻辑一致（3x3 盒式平均 + ylut + saturation 0.92）。 */
static void cpu_blit(int w, int h, int sw, int sh, int bpl,
                     const unsigned char *Y, const unsigned char *UV,
                     unsigned char *dst) {
    for (int dy = 0; dy < h; dy++) {
        int sy = (dy * sh) / h;
        const unsigned char *uvrow = UV + (size_t)(sy / 2) * sw;
        unsigned char *p = dst + (size_t)dy * bpl;
        const unsigned char *r0 = Y + (size_t)(sy > 0 ? sy - 1 : 0) * sw;
        const unsigned char *r1 = Y + (size_t)sy * sw;
        const unsigned char *r2 = Y + (size_t)(sy + 1 < sh ? sy + 1 : sh - 1) * sw;
        for (int dx = 0; dx < w; dx++) {
            int sx = (dx * sw) / w;
            int lx = sx > 0 ? sx - 1 : 0;
            int rx = sx + 1 < sw ? sx + 1 : sw - 1;
            int yy = (r0[lx] + r0[sx] + r0[rx] +
                      r1[lx] + r1[sx] + r1[rx] +
                      r2[lx] + r2[sx] + r2[rx] + 4) / 9;
            int U = uvrow[sx & ~1] - 128;
            int V = uvrow[(sx & ~1) + 1] - 128;
            int lum = ylut[yy];
            int r = cl(lum + ((359 * V) >> 8) * 235 / 256); /* saturation 0.92 */
            int g = cl(lum - ((88 * U + 183 * V) >> 8) * 235 / 256 - 3);
            int b = cl(lum + ((454 * U) >> 8) * 235 / 256);
            unsigned char *q = p + dx * 4;
            q[0] = (unsigned char)b;
            q[1] = (unsigned char)g;
            q[2] = (unsigned char)r;
            q[3] = 0;
        }
    }
}

/* 探测可用的 Xv NV12 端口（glamor textured video）。成功返回 port，失败返回 -1。 */
static int xv_probe(Display *d) {
    unsigned ver, rev, reqb, evb, errb;
    if (XvQueryExtension(d, &ver, &rev, &reqb, &evb, &errb) != Success) return -1;
    unsigned na = 0;
    XvAdaptorInfo *ai = NULL;
    if (XvQueryAdaptors(d, DefaultRootWindow(d), &na, &ai) != Success || !ai || na == 0) return -1;
    int found_port = -1;
    for (unsigned a = 0; a < na && found_port < 0; a++) {
        /* glamor textured video 是 XvImage 适配器（ImageMask），不是老式 XvVideo */
        if (!(ai[a].type & XvImageMask) || !(ai[a].type & XvInputMask)) continue;
        for (unsigned long p = 0; p < ai[a].num_ports; p++) {
            XvPortID port = ai[a].base_id + (XvPortID)p;
            if (XvGrabPort(d, port, CurrentTime) != Success) continue;
            int nf = 0;
            XvImageFormatValues *fmts = XvListImageFormats(d, port, &nf);
            int has_nv12 = 0;
            for (int i = 0; i < nf; i++) {
                if ((unsigned)fmts[i].id == XV_FOURCC_NV12) { has_nv12 = 1; break; }
            }
            if (fmts) XFree(fmts);
            if (has_nv12) { found_port = (int)port; break; }
            XvUngrabPort(d, port, CurrentTime);
        }
    }
    XvFreeAdaptorInfo(ai);
    return found_port;
}

int main(int argc, char **argv) {
    /* usage: cam_display x y w h fifo [src_w src_h] */
    if (argc < 6) { fprintf(stderr, "usage: %s x y w h fifo [src_w src_h]\n", argv[0]); return 1; }
    int x = atoi(argv[1]), y = atoi(argv[2]), w = atoi(argv[3]), h = atoi(argv[4]);
    char *fifo = argv[5];
    int sw = (argc >= 8) ? atoi(argv[6]) : w;
    int sh = (argc >= 8) ? atoi(argv[7]) : h;
    if (sw <= 0 || sh <= 0 || w <= 0 || h <= 0) return 1;
    Display *d = XOpenDisplay(NULL);
    if (!d) return 1;
    Window root = RootWindow(d, DefaultScreen(d));
    Visual *vis = DefaultVisual(d, DefaultScreen(d));
    int dep = DefaultDepth(d, DefaultScreen(d));
    Window win = XCreateSimpleWindow(d, root, x, y, w, h, 0, 0, 0);
    /* XShape 圆角裁切：与 HUD 取景框 chamfer(...,14) 贴合 */
    int sev = 0, serr = 0;
    if (XShapeQueryExtension(d, &sev, &serr)) {
        const int r = 14;
        static const int inset14[14] = {14,9,7,5,4,3,3,2,1,1,1,0,0,0};
        XRectangle *rects = malloc(sizeof(XRectangle) * (size_t)h);
        int nr = 0;
        for (int dy = 0; dy < h; dy++) {
            int edge = (dy < r) ? dy : ((dy >= h - r) ? (h - 1 - dy) : r);
            int ins = (edge < r) ? inset14[edge] : 0;
            rects[nr].x = (short)ins; rects[nr].y = (short)dy;
            rects[nr].width = (unsigned short)(w - 2 * ins); rects[nr].height = 1;
            nr++;
        }
        XShapeCombineRectangles(d, win, ShapeBounding, 0, 0, rects, nr, ShapeSet, YXBanded);
        free(rects);
    }
    GC gc = XCreateGC(d, win, 0, NULL);
    Pixmap pm = XCreatePixmap(d, win, 1, 1, 1);
    Pixmap mm = XCreatePixmap(d, win, 1, 1, 1);
    XColor black; memset(&black, 0, sizeof(black));
    Cursor empty = XCreatePixmapCursor(d, pm, mm, &black, &black, 0, 0);
    XDefineCursor(d, win, empty);
    if (!XShmQueryExtension(d)) { fprintf(stderr, "no shm\n"); return 1; }

    build_lut();
    size_t ys = (size_t)sw * sh, fsz = ys * 3 / 2;
    unsigned char *nv = malloc(fsz);
    unsigned char *dst = NULL;
    int bpl = 0;
    unsigned char *framebuf = nv;
    XImage *img = NULL;
    XShmSegmentInfo shm; memset(&shm, 0, sizeof(shm));
    shm.shmid = -1;

    /* ---- 路径 1：Xv NV12（GPU） ---- */
    int mode = 0; /* 0=cpu 1=xv 2=rga */
    XvPortID xvport = 0;
    XvImage *xvimg = NULL;
    XShmSegmentInfo xvshm; memset(&xvshm, 0, sizeof(xvshm));
    int xvp = xv_probe(d);
    fprintf(stderr, "xv: probe port=%d\n", xvp);
    if (xvp >= 0) {
        xvport = (XvPortID)xvp;
        xvimg = XvShmCreateImage(d, xvport, XV_FOURCC_NV12, "NV12", sw, sh, &xvshm);
        fprintf(stderr, "xv: shm img=%p data_size=%d need=%d\n", (void*)xvimg, xvimg ? xvimg->data_size : -1, (int)fsz);
        if (xvimg && xvimg->data_size >= (int)fsz) {
            xvshm.shmid = shmget(IPC_PRIVATE, (size_t)xvimg->data_size, IPC_CREAT | 0600);
            xvshm.shmaddr = shmat(xvshm.shmid, NULL, 0);
            xvshm.readOnly = False;
            xvimg->data = xvshm.shmaddr;
            int at = XShmAttach(d, &xvshm);
            fprintf(stderr, "xv: shm attach=%d\n", at);
            if (at) {
                mode = 1;
                framebuf = (unsigned char *)xvimg->data;
                fprintf(stderr, "xv: NV12 port %d via glamor (GPU convert+scale)\n", (int)xvport);
            }
        }
        if (mode != 1 && xvimg) { XFree(xvimg); xvimg = NULL; }
    }

    /* ---- 路径 2：RGA（2D 硬件引擎），Xv 不可用时 ---- */
    rga_buffer_t rsrc, rdst, rpat;
    im_rect srect; memset(&srect, 0, sizeof(srect));
    im_rect drect; memset(&drect, 0, sizeof(drect));
    im_rect prect; memset(&prect, 0, sizeof(prect));
    memset(&rpat, 0, sizeof(rpat));
    int rga_fail = 0;
    if (mode == 0) {
        img = XShmCreateImage(d, vis, dep, ZPixmap, NULL, &shm, w, h);
        if (img) {
            shm.shmid = shmget(IPC_PRIVATE, (size_t)img->bytes_per_line * h, IPC_CREAT | 0600);
            shm.shmaddr = shmat(shm.shmid, NULL, 0);
            shm.readOnly = False;
            img->data = shm.shmaddr;
            if (!XShmAttach(d, &shm)) { fprintf(stderr, "shm attach fail\n"); return 1; }
            dst = (unsigned char *)shm.shmaddr;
            bpl = img->bytes_per_line;
            rsrc = wrapbuffer_virtualaddr_t(nv, sw, sh, sw, sh, RK_FORMAT_YCbCr_420_SP);
            rdst = wrapbuffer_virtualaddr_t(dst, w, h, bpl / 4, h, RK_FORMAT_BGRA_8888);
            IM_STATUS st = improcess(rsrc, rdst, rpat, srect, drect, prect, 0);
            if (st == IM_STATUS_NOERROR || st == IM_STATUS_SUCCESS) {
                mode = 2;
                fprintf(stderr, "rga: enabled NV12(%dx%d) -> BGRA(%dx%d)\n", sw, sh, w, h);
            } else {
                fprintf(stderr, "rga: unavailable (%s), cpu blit\n", imStrError(st));
            }
        }
    }
    XSync(d, False);

    int fd = open(fifo, O_RDONLY);
    if (fd < 0) { perror("fifo"); return 1; }
    /* 管道缓冲扩到 1MB（默认 64KB）：单帧 2.15MB，写端与显示端锁步会因放帧抖动丢帧 */
    fcntl(fd, F_SETPIPE_SZ, 1 << 20);

    struct timeval t0, t1; gettimeofday(&t0, NULL);
    long n = 0;
    int warm = WARMUP_FRAMES;
    int mapped = 0;
    FILE *fpslog = fopen("/tmp/cam_display.log", "a");
    while (1) {
        size_t got = 0;
        while (got < fsz) {
            ssize_t r = read(fd, framebuf + got, fsz - got);
            if (r <= 0) goto done;
            got += (size_t)r;
        }
        if (warm > 0) {
            warm--;
            if (warm == 0) {
                XMapWindow(d, win);
                XFlush(d);
                mapped = 1;
            }
            continue;
        }
        if (!mapped) { XMapWindow(d, win); XFlush(d); mapped = 1; }
        if (mode == 1) {
            /* Xv/GPU：只做 Y 平面暗部抬升（~1ms），缩放+YUV→RGB 全在 Mali GPU */
            unsigned char *Y = framebuf;
            for (size_t i = 0; i < ys; i++) Y[i] = ylut[Y[i]];
            XvShmPutImage(d, xvport, win, gc, xvimg,
                          0, 0, sw, sh, 0, 0, w, h, False);
        } else if (mode == 2) {
            unsigned char *Y = nv;
            const unsigned char *UV = nv + ys;
            for (size_t i = 0; i < ys; i++) Y[i] = ylut[Y[i]];
            IM_STATUS st = improcess(rsrc, rdst, rpat, srect, drect, prect, 0);
            if (st != IM_STATUS_NOERROR && st != IM_STATUS_SUCCESS) {
                if (++rga_fail <= 3 || (rga_fail % 300) == 0)
                    fprintf(stderr, "rga: frame fail(%d) %s, cpu fallback\n", rga_fail, imStrError(st));
                cpu_blit(w, h, sw, sh, bpl, Y, UV, dst);
            }
            XShmPutImage(d, win, gc, img, 0, 0, 0, 0, w, h, False);
        } else {
            cpu_blit(w, h, sw, sh, bpl, nv, nv + ys, dst);
            XShmPutImage(d, win, gc, img, 0, 0, 0, 0, w, h, False);
        }
        XFlush(d);
        n++;
        if (n == 90) { gettimeofday(&t1, NULL); double dt=(t1.tv_sec-t0.tv_sec)+(t1.tv_usec-t0.tv_usec)/1e6;
            fprintf(stderr, "90 frames in %.3fs (%.1f fps)\n", dt, 90.0/dt);
            if (fpslog) {
                char tsbuf[32];
                time_t nowt = time(NULL);
                strftime(tsbuf, sizeof(tsbuf), "%H:%M:%S", localtime(&nowt));
                fprintf(fpslog, "%s 90 frames %.3fs (%.1f fps)\n", tsbuf, dt, 90.0/dt);
                fflush(fpslog);
                n = 0; t0 = t1;
            } }
    }
done:
    close(fd); free(nv);
    if (fpslog) fclose(fpslog);
    if (mode == 1) {
        XShmDetach(d, &xvshm);
        shmdt(xvshm.shmaddr); shmctl(xvshm.shmid, IPC_RMID, NULL);
        if (xvimg) XFree(xvimg);
        XvUngrabPort(d, xvport, CurrentTime);
    } else if (img) {
        XShmDetach(d, &shm);
        shmdt(shm.shmaddr); shmctl(shm.shmid, IPC_RMID, NULL);
        XDestroyImage(img);
    }
    XFreeGC(d, gc); XDestroyWindow(d, win); XCloseDisplay(d);
    return 0;
}
