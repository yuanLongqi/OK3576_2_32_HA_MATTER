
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

static inline int cl(int v) { return v < 0 ? 0 : (v > 255 ? 255 : v); }

int main(int argc, char **argv) {
    if (argc < 6) { fprintf(stderr, "usage: %s x y w h fifo\n", argv[0]); return 1; }
    int x = atoi(argv[1]), y = atoi(argv[2]), w = atoi(argv[3]), h = atoi(argv[4]);
    char *fifo = argv[5];
    Display *d = XOpenDisplay(NULL);
    if (!d) return 1;
    Window root = RootWindow(d, DefaultScreen(d));
    Visual *vis = DefaultVisual(d, DefaultScreen(d));
    int dep = DefaultDepth(d, DefaultScreen(d));
    Window win = XCreateSimpleWindow(d, root, x, y, w, h, 0, 0, 0);
    XMapWindow(d, win); XFlush(d);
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
    size_t ys = (size_t)w * h, fsz = ys * 3 / 2;
    unsigned char *nv = malloc(fsz);
    unsigned char *dst = (unsigned char *)shm.shmaddr;
    int bpl = img->bytes_per_line;
    struct timeval t0, t1; gettimeofday(&t0, NULL);
    long n = 0;
    /* 自适应灰世界白平衡：ISP AWB 在单调绿场景下会把 U/V 压到 ~114/106，
       这里按色度均值做每帧补偿，1/8 平滑约 0.5s 收敛；AWB 正常时自动归零。 */
    int wb_du = 0, wb_dv = 0, wb_init = 0;
    while (1) {
        size_t got = 0;
        while (got < fsz) {
            ssize_t r = read(fd, nv + got, fsz - got);
            if (r <= 0) goto done;
            got += (size_t)r;
        }
        const unsigned char *Y = nv, *UV = nv + ys;
        long su = 0, sv = 0, sc = 0;
        for (int yy = 0; yy < h; yy += 4) {
            const unsigned char *uv = UV + (size_t)(yy / 2) * w;
            for (int xx = 0; xx < w; xx += 4) {
                su += uv[0]; sv += uv[1]; sc++;
                uv += 4;
            }
        }
        int tdu = 128 - (int)(su / sc), tdv = 128 - (int)(sv / sc);
        if (tdu > 32) tdu = 32; if (tdu < -32) tdu = -32;
        if (tdv > 32) tdv = 32; if (tdv < -32) tdv = -32;
        if (!wb_init) { wb_du = tdu; wb_dv = tdv; wb_init = 1; }
        else { wb_du += (tdu - wb_du + 7) / 8; wb_dv += (tdv - wb_dv + 7) / 8; }
        for (int yy = 0; yy < h; yy += 2) {
            unsigned char *p0 = dst + (size_t)yy * bpl;
            unsigned char *p1 = p0 + bpl;
            const unsigned char *y0 = Y + (size_t)yy * w;
            const unsigned char *y1 = y0 + w;
            const unsigned char *uv = UV + (size_t)(yy / 2) * w;
            for (int xx = 0; xx < w; xx += 2) {
                int U = uv[0] - 128 + wb_du, V = uv[1] - 128 + wb_dv;
                int rv = (359 * V) >> 8;
                int gu = -((88 * U + 183 * V) >> 8) - 3;
                int bu = (454 * U) >> 8;
                int y[4] = { y0[xx], y0[xx+1], y1[xx], y1[xx+1] };
                unsigned char *q[4] = { p0 + xx*4, p0 + (xx+1)*4, p1 + xx*4, p1 + (xx+1)*4 };
                for (int k = 0; k < 4; k++) {
                    int lum = ((y[k] - 16) * 276) >> 8; /* contrast 1.08 */
                    int r = cl(lum + ((rv * 225) >> 8)); /* saturation 0.88 */
                    int g = cl(lum + ((gu * 225) >> 8));
                    int b = cl(lum + ((bu * 225) >> 8));
                    q[k][0] = (unsigned char)b;
                    q[k][1] = (unsigned char)g;
                    q[k][2] = (unsigned char)r;
                    q[k][3] = 0;
                }
                uv += 2;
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
