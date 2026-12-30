
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/ipc.h>
#include <sys/shm.h>
#include <sys/time.h>
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/extensions/XShm.h>
#include <X11/extensions/shape.h>

static inline int cl(int v) { return v < 0 ? 0 : (v > 255 ? 255 : v); }

/* 预热帧数：RKISP 开流后 AE/AWB 约 5~30 帧收敛，期间不显示窗口，
   避免首次上电/刚进预览时看到发暗或偏色画面。 */
#define WARMUP_FRAMES 30

int main(int argc, char **argv) {
    /* usage: cam_display x y w h fifo [src_w src_h]
       源 NV12 尺寸默认等于窗口尺寸；传入 src_w/src_h 时双线性缩放铺满窗口。 */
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
    /* XShape 圆角裁切：与 HUD 取景框 chamfer(...,14) 贴合，避免矩形画面盖住圆角 */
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
    XShmSegmentInfo shm; memset(&shm, 0, sizeof(shm));
    XImage *img = XShmCreateImage(d, vis, dep, ZPixmap, NULL, &shm, w, h);
    if (!img) return 1;
    shm.shmid = shmget(IPC_PRIVATE, (size_t)img->bytes_per_line * h, IPC_CREAT | 0600);
    shm.shmaddr = shmat(shm.shmid, NULL, 0);
    shm.readOnly = False;
    img->data = shm.shmaddr;
    if (!XShmAttach(d, &shm)) return 1;
    XSync(d, False);
    int fd = open(fifo, O_RDONLY);
    if (fd < 0) { perror("fifo"); return 1; }
    /* 暗部抬升（gamma~0.78 的整点近似）：AE 为保高光时暗背景被压到 Y≈20，
       原 (y-16)*1.08 会再压成近黑；这里 0..48 提升 1.5x，高光 235 保持不变，
       与亮白 HUD 卡片协调且不改动原厂 ISP/IQ/3A。 */
    unsigned char ylut[256];
    for (int i = 0; i < 256; i++) {
        int t = i - 16;
        if (t < 0) t = 0;
        if (t > 219) t = 219;
        int v = (t < 48) ? (t * 72) / 48 : (72 + ((t - 48) * 147) / 171);
        ylut[i] = (unsigned char)cl(v + 16);
    }
    size_t ys = (size_t)sw * sh, fsz = ys * 3 / 2;
    unsigned char *nv = malloc(fsz);
    unsigned char *dst = (unsigned char *)shm.shmaddr;
    int bpl = img->bytes_per_line;
    struct timeval t0, t1; gettimeofday(&t0, NULL);
    long n = 0;
    /* 自适应灰世界白平衡：ISP AWB 在单调绿场景下会把 U/V 压到 ~117/96，
       这里按色度均值做每帧补偿，1/8 平滑约 0.5s 收敛；AWB 正常时自动归零。 */
    int wb_du = 0, wb_dv = 0, wb_init = 0;
    int warm = WARMUP_FRAMES;
    int mapped = 0;
    while (1) {
        size_t got = 0;
        while (got < fsz) {
            ssize_t r = read(fd, nv + got, fsz - got);
            if (r <= 0) goto done;
            got += (size_t)r;
        }
        const unsigned char *Y = nv, *UV = nv + ys;
        long su = 0, sv = 0, sc = 0;
        for (int yy = 0; yy < sh; yy += 4) {
            const unsigned char *uv = UV + (size_t)(yy / 2) * sw;
            for (int xx = 0; xx < sw; xx += 4) {
                su += uv[0]; sv += uv[1]; sc++;
                uv += 4;
            }
        }
        int tdu = 128 - (int)(su / sc);
        int tdv = 128 - (int)(sv / sc);
        if (tdu > 0) tdu = 0;
        if (tdu < 0) tdu = 0;
        if (tdv > 0) tdv = 0;
        if (tdv < 0) tdv = 0;
        if (!wb_init) { wb_du = tdu; wb_dv = tdv; wb_init = 1; }
        else { wb_du += (tdu - wb_du + 7) / 8; wb_dv += (tdv - wb_dv + 7) / 8; }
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
        for (int dy = 0; dy < h; dy++) {
            int sy = (dy * sh) / h;
            int ysx = sy;
            const unsigned char *uvrow = UV + (size_t)(ysx / 2) * sw;
            unsigned char *p = dst + (size_t)dy * bpl;
            const unsigned char *r0 = Y + (size_t)(sy > 0 ? sy - 1 : 0) * sw;
            const unsigned char *r1 = Y + (size_t)sy * sw;
            const unsigned char *r2 = Y + (size_t)(sy + 1 < sh ? sy + 1 : sh - 1) * sw;
            for (int dx = 0; dx < w; dx++) {
                int sx = (dx * sw) / w;
                int lx = sx > 0 ? sx - 1 : 0;
                int rx = sx + 1 < sw ? sx + 1 : sw - 1;
                /* 3x3 盒式平均：1600x896 高分辨率降采样到 584x328，
                   抑制高增益噪点与混叠，比单点/双线性取样更干净清晰 */
                int yy = (r0[lx] + r0[sx] + r0[rx] +
                          r1[lx] + r1[sx] + r1[rx] +
                          r2[lx] + r2[sx] + r2[rx] + 4) / 9;
                /* 按亮度加权白平衡：中间调满额去绿，高光衰减避免窗户偏粉，暗部减半 */
                int wnum = 256;
                if (yy > 180) wnum = 256 - (179 * (yy - 180)) / 55;
                else if (yy < 40) wnum = 128 + (128 * yy) / 40;
                if (wnum < 64) wnum = 64;
                int uidx = sx & ~1;
                int U = uvrow[uidx] - 128 + ((wb_du * wnum) >> 8);
                int V = uvrow[uidx + 1] - 128 + ((wb_dv * wnum) >> 8);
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
        XShmPutImage(d, win, gc, img, 0, 0, 0, 0, w, h, False);
        XFlush(d);
        n++;
        if (n == 90) { gettimeofday(&t1, NULL); double dt=(t1.tv_sec-t0.tv_sec)+(t1.tv_usec-t0.tv_usec)/1e6;
            fprintf(stderr, "90 frames in %.3fs (%.1f fps)\n", dt, 90.0/dt); }
    }
done:
    close(fd); free(nv);
    shmdt(shm.shmaddr); shmctl(shm.shmid, IPC_RMID, NULL);
    XDestroyImage(img); XFreeGC(d, gc); XDestroyWindow(d, win); XCloseDisplay(d);
    return 0;
}
