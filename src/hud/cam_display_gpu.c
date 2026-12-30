/*
 * OK3576-C CAM1 GPU 预览（EGL X11 + OpenGL ES 2.0 / Mali-G52）
 * 用法: cam_display_gpu x y w h fifo
 * 与 cam_display.c 接口一致，但 NV12→XRGB 与白平衡由 GPU 着色器完成，
 * 替代 CPU 整数循环；需 LD_PRELOAD=/lib/aarch64-linux-gnu/libmali-hook.so。
 * 编译: gcc -O2 -o cam_display_gpu cam_display_gpu.c -lEGL -lGLESv2 -lX11
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <time.h>
#include <X11/Xlib.h>
#include <EGL/egl.h>
#include <GLES2/gl2.h>

static const char *VS =
    "attribute vec2 a_pos; attribute vec2 a_uv; varying vec2 v_uv;"
    "void main(){ gl_Position=vec4(a_pos,0.0,1.0); v_uv=a_uv; }\n";
static const char *FS =
    "precision mediump float; varying vec2 v_uv;"
    "uniform sampler2D u_y; uniform sampler2D u_uv;"
    "uniform vec2 u_wb;"
    "void main(){"
    "  float Y = texture2D(u_y, v_uv).r;"
    "  vec2 uv = texture2D(u_uv, v_uv).rg;"
    "  float U = (uv.r - 0.5) + u_wb.x;"
    "  float V = (uv.g - 0.5) + u_wb.y;"
    "  float lum = (Y - 0.0627) * 1.08;"       /* contrast 1.08 */
    "  float r = lum + 1.402 * V * 0.88;"      /* saturation 0.88 */
    "  float g = lum - (0.344 * U + 0.714 * V) * 0.88 - 0.012;"
    "  float b = lum + 1.772 * U * 0.88;"
    "  gl_FragColor = vec4(clamp(r,0.0,1.0), clamp(g,0.0,1.0), clamp(b,0.0,1.0), 1.0);"
    "}\n";
static GLuint shader(GLenum t, const char *s) {
    GLuint h = glCreateShader(t); glShaderSource(h,1,&s,NULL); glCompileShader(h);
    GLint ok=0; glGetShaderiv(h,GL_COMPILE_STATUS,&ok);
    if(!ok){ char b[512]; glGetShaderInfoLog(h,512,NULL,b); fprintf(stderr,"shader:%s\n",b); exit(2); }
    return h;
}
static double now(void){ struct timespec ts; clock_gettime(CLOCK_MONOTONIC,&ts); return ts.tv_sec+ts.tv_nsec/1e9; }
int main(int argc, char **argv) {
    if (argc < 6) { fprintf(stderr,"usage: %s x y w h fifo\n",argv[0]); return 1; }
    int x=atoi(argv[1]), y=atoi(argv[2]), w=atoi(argv[3]), h=atoi(argv[4]);
    char *fifo=argv[5];
    Display *d = XOpenDisplay(NULL); if(!d) return 1;
    Window root=RootWindow(d,DefaultScreen(d));
    Window win=XCreateSimpleWindow(d,root,x,y,w,h,0,0,0);
    XMapWindow(d,win); XFlush(d);

    EGLDisplay ed = eglGetDisplay((EGLNativeDisplayType)d);
    if(ed==EGL_NO_DISPLAY || !eglInitialize(ed,NULL,NULL)){ fprintf(stderr,"egl init fail\n"); return 1; }
    eglBindAPI(EGL_OPENGL_ES_API);
    EGLConfig cfg; EGLint nc=0;
    EGLint att[]={EGL_SURFACE_TYPE,EGL_WINDOW_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES2_BIT,
                  EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_NONE};
    if(!eglChooseConfig(ed,att,&cfg,1,&nc)||nc<1){ fprintf(stderr,"egl cfg fail\n"); return 1; }
    EGLContext ctx=eglCreateContext(ed,cfg,EGL_NO_CONTEXT,(EGLint[]){EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE});
    EGLSurface surf=eglCreateWindowSurface(ed,cfg,win,NULL);
    if(!eglMakeCurrent(ed,surf,surf,ctx)){ fprintf(stderr,"egl make current fail\n"); return 1; }

    GLuint prog=glCreateProgram();
    glAttachShader(prog,shader(GL_VERTEX_SHADER,VS));
    glAttachShader(prog,shader(GL_FRAGMENT_SHADER,FS));
    glLinkProgram(prog); glUseProgram(prog);
    GLint loc_wb=glGetUniformLocation(prog,"u_wb");
    float pos[]={-1,-1, 1,-1, -1,1, 1,1};
    float uvq[]={0,1, 1,1, 0,0, 1,0};
    GLuint vb;
    glGenBuffers(1,&vb); glBindBuffer(GL_ARRAY_BUFFER,vb);
    glBufferData(GL_ARRAY_BUFFER,sizeof(pos),pos,GL_STATIC_DRAW);
    GLint ap=glGetAttribLocation(prog,"a_pos");
    glVertexAttribPointer(ap,2,GL_FLOAT,GL_FALSE,0,(void*)0); glEnableVertexAttribArray(ap);
    GLuint vu; glGenBuffers(1,&vu); glBindBuffer(GL_ARRAY_BUFFER,vu);
    glBufferData(GL_ARRAY_BUFFER,sizeof(uvq),uvq,GL_STATIC_DRAW);
    GLint au=glGetAttribLocation(prog,"a_uv");
    glVertexAttribPointer(au,2,GL_FLOAT,GL_FALSE,0,(void*)0); glEnableVertexAttribArray(au);

    GLuint ty,tuv;
    glGenTextures(1,&ty); glBindTexture(GL_TEXTURE_2D,ty);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    glGenTextures(1,&tuv); glBindTexture(GL_TEXTURE_2D,tuv);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    glUniform1i(glGetUniformLocation(prog,"u_y"),0);
    glUniform1i(glGetUniformLocation(prog,"u_uv"),1);

    int fd=open(fifo,O_RDONLY); if(fd<0){ perror("fifo"); return 1; }
    size_t ys=(size_t)w*h, fsz=ys*3/2;
    unsigned char *nv=malloc(fsz);
    if(!nv) return 1;
    int wb_du=0, wb_dv=0, wb_init=0;
    double t0=now(); long n=0;
    while(1){
        size_t got=0;
        while(got<fsz){ ssize_t r=read(fd,nv+got,fsz-got); if(r<=0) goto done; got+=(size_t)r; }
        const unsigned char *UV=nv+ys;
        long su=0,sv=0,sc=0;
        for(int yy=0; yy<h; yy+=4){
            const unsigned char *uv=UV+(size_t)(yy/2)*w;
            for(int xx=0; xx<w; xx+=4){ su+=uv[0]; sv+=uv[1]; sc++; uv+=4; }
        }
        int tdu=128-(int)(su/sc), tdv=128-(int)(sv/sc);
        if(tdu>32) tdu=32; if(tdu<-32) tdu=-32;
        if(tdv>32) tdv=32; if(tdv<-32) tdv=-32;
        if(!wb_init){ wb_du=tdu; wb_dv=tdv; wb_init=1; }
        else { wb_du+=(tdu-wb_du+7)/8; wb_dv+=(tdv-wb_dv+7)/8; }
        glActiveTexture(GL_TEXTURE0); glBindTexture(GL_TEXTURE_2D,ty);
        glPixelStorei(GL_UNPACK_ALIGNMENT,1);
        glTexImage2D(GL_TEXTURE_2D,0,GL_LUMINANCE,w,h,0,GL_LUMINANCE,GL_UNSIGNED_BYTE,nv);
        glActiveTexture(GL_TEXTURE1); glBindTexture(GL_TEXTURE_2D,tuv);
        glTexImage2D(GL_TEXTURE_2D,0,GL_LUMINANCE_ALPHA,w/2,h/2,0,GL_LUMINANCE_ALPHA,GL_UNSIGNED_BYTE,UV);
        glUniform2f(loc_wb,(float)wb_du/255.0f,(float)wb_dv/255.0f);
        glViewport(0,0,w,h);
        glDrawArrays(GL_TRIANGLE_STRIP,0,4);
        eglSwapBuffers(ed,surf);
        n++;
        if(n==90){ double dt=now()-t0; fprintf(stderr,"GPU 90 frames in %.3fs (%.1f fps) renderer=%s\n",dt,90.0/dt,glGetString(GL_RENDERER)); }
    }
done:
    close(fd); free(nv);
    eglDestroySurface(ed,surf); eglDestroyContext(ed,ctx); eglTerminate(ed);
    XDestroyWindow(d,win); XCloseDisplay(d);
    return 0;
}
