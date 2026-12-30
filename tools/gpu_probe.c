/*
 * OK3576-C Mali-G52 GPU 绘制验证（EGL X11 + OpenGL ES 3.0）
 * 编译: gcc -O2 -o gpu_probe gpu_probe.c -lEGL -lGLESv2 -lX11
 * 运行: LD_PRELOAD=/lib/aarch64-linux-gnu/libmali-hook.so DISPLAY=:0 ./gpu_probe [frames]
 * 输出: GL_RENDERER / 帧数 / 耗时 / FPS；绘制彩色渐变旋转三角形。
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <X11/Xlib.h>
#include <EGL/egl.h>
#include <GLES3/gl3.h>

static const char *VS =
    "#version 300 es\n"
    "in vec2 a_pos; in vec3 a_col; out vec3 v_col;"
    "uniform float u_ang;"
    "void main(){ float c=cos(u_ang), s=sin(u_ang);"
    "  vec2 p=vec2(a_pos.x*c-a_pos.y*s, a_pos.x*s+a_pos.y*c);"
    "  gl_Position=vec4(p,0.0,1.0); v_col=a_col; }\n";
static const char *FS =
    "#version 300 es\n"
    "precision mediump float; in vec3 v_col; out vec4 o;"
    "void main(){ o=vec4(v_col,1.0); }\n";

static GLuint shader(GLenum type, const char *src) {
    GLuint s = glCreateShader(type);
    glShaderSource(s, 1, &src, NULL);
    glCompileShader(s);
    GLint ok = 0; glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) { char buf[512]; glGetShaderInfoLog(s, 512, NULL, buf);
               fprintf(stderr, "shader: %s\n", buf); exit(2); }
    return s;
}
static double now(void) {
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec / 1e9;
}
int main(int argc, char **argv) {
    int frames = argc > 1 ? atoi(argv[1]) : 180;
    Display *d = XOpenDisplay(NULL);
    if (!d) { fprintf(stderr, "no display\n"); return 1; }
    Window root = RootWindow(d, DefaultScreen(d));
    Window win = XCreateSimpleWindow(d, root, 0, 0, 1024, 600, 0, 0, 0);
    XMapWindow(d, win); XFlush(d);

    EGLDisplay ed = eglGetDisplay((EGLNativeDisplayType)d);
    if (ed == EGL_NO_DISPLAY || !eglInitialize(ed, NULL, NULL)) {
        fprintf(stderr, "eglInitialize failed\n"); return 1;
    }
    eglBindAPI(EGL_OPENGL_ES_API);
    EGLConfig cfg; EGLint ncfg = 0;
    EGLint attr[] = { EGL_SURFACE_TYPE, EGL_WINDOW_BIT,
                      EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT,
                      EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_NONE };
    if (!eglChooseConfig(ed, attr, &cfg, 1, &ncfg) || ncfg < 1) {
        fprintf(stderr, "eglChooseConfig failed\n"); return 1;
    }
    EGLContext ctx = eglCreateContext(ed, cfg, EGL_NO_CONTEXT,
                      (EGLint[]){ EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE });
    EGLSurface surf = eglCreateWindowSurface(ed, cfg, win, NULL);
    if (ctx == EGL_NO_CONTEXT || surf == EGL_NO_SURFACE ||
        !eglMakeCurrent(ed, surf, surf, ctx)) {
        fprintf(stderr, "eglMakeCurrent failed\n"); return 1;
    }
    printf("GL_VENDOR=%s\nGL_RENDERER=%s\nGL_VERSION=%s\n",
           glGetString(GL_VENDOR), glGetString(GL_RENDERER), glGetString(GL_VERSION));
    fflush(stdout);

    GLuint prog = glCreateProgram();
    glAttachShader(prog, shader(GL_VERTEX_SHADER, VS));
    glAttachShader(prog, shader(GL_FRAGMENT_SHADER, FS));
    glLinkProgram(prog); glUseProgram(prog);
    GLint loc_ang = glGetUniformLocation(prog, "u_ang");
    float verts[] = { 0, 0.75, 1,0.2,0.2,  -0.65,-0.5, 0.2,1,0.2,  0.65,-0.5, 0.2,0.4,1 };
    GLuint vao, vbo;
    glGenVertexArrays(1, &vao); glBindVertexArray(vao);
    glGenBuffers(1, &vbo); glBindBuffer(GL_ARRAY_BUFFER, vbo);
    glBufferData(GL_ARRAY_BUFFER, sizeof(verts), verts, GL_STATIC_DRAW);
    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 5*sizeof(float), (void*)0);
    glEnableVertexAttribArray(0);
    glVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, 5*sizeof(float), (void*)(2*sizeof(float)));
    glEnableVertexAttribArray(1);

    double t0 = now();
    for (int i = 0; i < frames; i++) {
        glViewport(0, 0, 1024, 600);
        glClearColor(0.02f, 0.03f, 0.05f, 1.0f);
        glClear(GL_COLOR_BUFFER_BIT);
        glUniform1f(loc_ang, (float)i * 0.02f);
        glDrawArrays(GL_TRIANGLES, 0, 3);
        eglSwapBuffers(ed, surf);
    }
    double dt = now() - t0;
    printf("FRAMES=%d TIME=%.3fs FPS=%.1f\n", frames, dt, frames / dt);
    eglDestroySurface(ed, surf); eglDestroyContext(ed, ctx); eglTerminate(ed);
    XDestroyWindow(d, win); XCloseDisplay(d);
    return 0;
}
