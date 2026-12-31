CC ?= gcc
CFLAGS ?= -O3 -Wall
LDLIBS = -lX11 -lXext -lXv -lrga

all: cam_display

cam_display: cam_display.c
	$(CC) $(CFLAGS) -o $@ $< $(LDLIBS)

clean:
	rm -f cam_display

.PHONY: all clean
