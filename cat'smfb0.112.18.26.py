import pygame
import sys
import os
import math
import struct
import random
import json
import subprocess
import tempfile
import shutil
import zipfile
import xml.etree.ElementTree as ET
import urllib.parse
from collections import deque

# Tk after pygame/SDL on macOS crashes. Use Tk only in a child process there.
if sys.platform != "darwin":
    import tkinter as tk
    from tkinter import filedialog


# -------------------------
# DIALOG FILE HELPERS (cross-platform)
# -------------------------
def _open_level_filetypes():
    return [
        ("SMBX level (.lvl)", "*.lvl"),
        ("LunaLua (.38a)", "*.38a"),
        ("Moondust / PGE (.lvlx)", "*.lvlx"),
        ("All files", "*.*"),
    ]


def _save_level_filetypes():
    return [
        ("SMBX 1.3 binary (.lvl)", "*.lvl"),
        ("LunaLua archive (.38a)", "*.38a"),
        ("Moondust LVLX (.lvlx)", "*.lvlx"),
        ("All files", "*.*"),
    ]


def _save_dialog_initial(suggested_name, initial_dir):
    base = suggested_name or ""
    initialfile = os.path.basename(base) if base else ""
    start = initial_dir
    if not start and base:
        d = os.path.dirname(os.path.abspath(base))
        if d and os.path.isdir(d):
            start = d
    if not start:
        start = os.path.expanduser("~")
    if not os.path.isdir(start):
        start = os.path.expanduser("~")
    return start, initialfile


def _tk_subprocess_open(initialdir, title, filetypes):
    code = (
        "import tkinter as tk\n"
        "from tkinter import filedialog\n"
        "root = tk.Tk()\n"
        "root.withdraw()\n"
        "root.attributes('-topmost', True)\n"
        "root.update_idletasks()\n"
        "try:\n"
        " p = filedialog.askopenfilename(\n"
        f"  title={title!r},\n"
        f"  filetypes={filetypes!r},\n"
        f"  initialdir={initialdir!r},\n"
        " )\n"
        " print(p or '', end='')\n"
        "finally:\n"
        " root.destroy()\n"
    )
    r = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=600,
    )
    return (r.stdout or "").strip() or None


def _tk_subprocess_save(initialdir, initialfile, title, defaultextension, filetypes):
    code = (
        "import tkinter as tk\n"
        "from tkinter import filedialog\n"
        "root = tk.Tk()\n"
        "root.withdraw()\n"
        "root.attributes('-topmost', True)\n"
        "root.update_idletasks()\n"
        "try:\n"
        " p = filedialog.asksaveasfilename(\n"
        f"  title={title!r},\n"
        f"  defaultextension={defaultextension!r},\n"
        f"  filetypes={filetypes!r},\n"
        f"  initialfile={initialfile!r},\n"
        f"  initialdir={initialdir!r},\n"
        " )\n"
        " print(p or '', end='')\n"
        "finally:\n"
        " root.destroy()\n"
    )
    r = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=600,
    )
    return (r.stdout or "").strip() or None


def ask_open_level_path(initial_dir=None):
    start = initial_dir or os.path.expanduser("~")
    if not os.path.isdir(start):
        start = os.path.expanduser("~")
    fts = _open_level_filetypes()
    if sys.platform == "darwin":
        path = _tk_subprocess_open(start, "Open Level", fts)
    else:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        root.update_idletasks()
        try:
            path = filedialog.askopenfilename(
                parent=root,
                title="Open Level",
                filetypes=fts,
                initialdir=start,
            )
        finally:
            root.destroy()
        path = path if path else None
    return path if path else None


def ask_save_level_path(suggested_name="level.lvl", initial_dir=None):
    base = suggested_name or "level.lvl"
    start, initialfile = _save_dialog_initial(base, initial_dir)
    ext = os.path.splitext(initialfile)[1].lower()
    defaultext = ext if ext in (".lvl", ".38a", ".lvlx") else ".lvl"
    fts = _save_level_filetypes()
    if sys.platform == "darwin":
        path = _tk_subprocess_save(
            start, initialfile, "Save Level As", defaultext, fts
        )
    else:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        root.update_idletasks()
        try:
            path = filedialog.asksaveasfilename(
                parent=root,
                title="Save Level As",
                defaultextension=defaultext,
                filetypes=fts,
                initialfile=initialfile,
                initialdir=start,
            )
        finally:
            root.destroy()
    if not path:
        return None
    if not os.path.splitext(path)[1]:
        path += defaultext
    return path


def ask_save_json_path(suggested_name="level.json", initial_dir=None):
    base = suggested_name or "level.json"
    start, initialfile = _save_dialog_initial(base, initial_dir)
    json_types = [
        ("JSON (*.json)", "*.json"),
        ("All files", "*.*"),
    ]
    if sys.platform == "darwin":
        path = _tk_subprocess_save(
            start, initialfile, "Export Level as JSON", ".json", json_types
        )
    else:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        root.update_idletasks()
        try:
            path = filedialog.asksaveasfilename(
                parent=root,
                title="Export Level as JSON",
                defaultextension=".json",
                filetypes=json_types,
                initialfile=initialfile,
                initialdir=start,
            )
        finally:
            root.destroy()
    if not path:
        return None
    if not path.lower().endswith(".json"):
        path += ".json"
    return path


# -------------------------
# CONSTANTS & CONFIG
# -------------------------
WINDOW_WIDTH, WINDOW_HEIGHT = 1024, 700
SIDEBAR_WIDTH = 200
MENU_HEIGHT = 20
TOOLBAR_HEIGHT = 26
STATUSBAR_HEIGHT = 24
CANVAS_X = SIDEBAR_WIDTH
CANVAS_Y = MENU_HEIGHT + TOOLBAR_HEIGHT
CANVAS_WIDTH = WINDOW_WIDTH - SIDEBAR_WIDTH
CANVAS_HEIGHT = WINDOW_HEIGHT - CANVAS_Y - STATUSBAR_HEIGHT

GRID_SIZE = 32
FPS = 60
ZOOM_MIN, ZOOM_MAX = 0.25, 4.0
ZOOM_STEP = 0.25

SYS_BG         = (212, 208, 200)
SYS_BTN_FACE   = (212, 208, 200)
SYS_BTN_LIGHT  = (255, 255, 255)
SYS_BTN_DARK   = (128, 128, 128)
SYS_BTN_DK_SHD = (64,  64,  64)
SYS_WINDOW     = (255, 255, 255)
SYS_HIGHLIGHT  = (0,   0,   128)
SYS_HIGHLIGHT2 = (51, 153, 255)
SYS_TEXT       = (0,   0,   0)
WHITE  = (255, 255, 255)
BLACK  = (0,   0,   0)
RED    = (255, 0,   0)
GREEN  = (0,   200, 0)
BLUE   = (0,   0,   255)
YELLOW = (255, 255, 0)
GRAY   = (128, 128, 128)
SMBX_GRID = (40, 40, 40)

GRAVITY           = 0.5
JUMP_STRENGTH     = -10
MOVE_SPEED        = 4
TERMINAL_VELOCITY = 10

pygame.init()
try:
    pygame.display.set_caption("mariofanbuilder by ac kondo v0.1")
except Exception:
    pass
FONT       = pygame.font.Font(None, 20)
FONT_MENU  = pygame.font.Font(None, 20)
FONT_SMALL = pygame.font.Font(None, 16)
FONT_TITLE = pygame.font.Font(None, 28)


# -------------------------
# SMBX ID MAPPINGS (EXTENDED)
# -------------------------
TILE_SMBX_IDS = {
    'ground':1, 'grass':2, 'sand':3, 'dirt':4,
    'brick':45, 'question':34, 'pipe_vertical':112, 'pipe_horizontal':113,
    'platform':159, 'coin':10, 'bridge':47,
    'stone':48, 'ice':55, 'mushroom_platform':91, 'pswitch':60,
    'slope_left':182, 'slope_right':183, 'water':196, 'lava':197,
    'conveyor_left':188, 'conveyor_right':189, 'semisolid':190,
}
BGO_SMBX_IDS  = {'cloud':5, 'bush':6, 'hill':7, 'fence':8, 'bush_3':9, 'tree':10,
                 'castle':11, 'waterfall':12, 'sign':13, 'fence2':14, 'fence3':15}
NPC_SMBX_IDS  = {
    'goomba':1, 'koopa_green':2, 'koopa_red':3, 'paratroopa_green':4,
    'paratroopa_red':5, 'piranha':6, 'hammer_bro':7, 'lakitu':8,
    'mushroom':9, 'flower':10, 'star':11, '1up':12,
    'buzzy':13, 'spiny':14, 'cheep':15, 'blooper':16, 'thwomp':17, 'bowser':18, 'boo':19,
    'podoboo':20, 'piranha_fire':21, 'sledge_bro':22, 'rotodisc':23,
    'burner':24, 'cannon':25, 'bullet_bill':26, 'bowser_statue':27,
    'grinder':28, 'fishbone':29, 'dry_bones':30, 'boo_ring':31,
    'bomber_bill':32, 'bony_beetle':33, 'skull_platform':34,
}
TILE_ID_TO_NAME = {v:k for k,v in TILE_SMBX_IDS.items()}
BGO_ID_TO_NAME  = {v:k for k,v in BGO_SMBX_IDS.items()}
NPC_ID_TO_NAME  = {v:k for k,v in NPC_SMBX_IDS.items()}


# -------------------------
# THEMES (for fallback colors)
# -------------------------
themes = {
    'SMB1': {
        'background':(92,148,252), 'ground':(0,128,0), 'brick':(180,80,40),
        'question':(255,200,0), 'coin':(255,255,0), 'pipe_vertical':(0,200,0),
        'pipe_horizontal':(0,180,0), 'platform':(139,69,19), 'goomba':(200,100,0),
        'koopa_green':(0,200,50), 'koopa_red':(200,50,50), 'mushroom':(255,0,200),
        'flower':(255,140,0), 'star':(255,230,0), 'bgo_cloud':(220,220,220),
        'bgo_bush':(0,160,0), 'bgo_hill':(100,200,100), 'bgo_tree':(0,120,0),
        'grass':(60,180,60), 'sand':(220,200,100), 'dirt':(150,100,60),
        'stone':(140,140,140), 'ice':(160,220,255), 'bridge':(160,100,40),
        'mushroom_platform':(200,100,200), 'pswitch':(80,80,200),
        'slope_left':(180,180,0), 'slope_right':(180,180,0), 'water':(0,100,255),
        'lava':(255,80,0), 'conveyor_left':(100,100,100), 'conveyor_right':(100,100,100),
        'semisolid':(150,150,200),
    },
    'SMB3': {
        'background':(0,0,0), 'ground':(160,120,80), 'brick':(180,100,60),
        'question':(255,210,0), 'coin':(255,255,100), 'pipe_vertical':(0,180,0),
        'pipe_horizontal':(0,160,0), 'platform':(100,100,100), 'goomba':(255,50,50),
        'koopa_green':(0,200,0), 'koopa_red':(200,0,0), 'mushroom':(255,100,200),
        'flower':(255,150,0), 'star':(255,255,0), 'bgo_cloud':(150,150,150),
        'bgo_bush':(0,100,0), 'bgo_hill':(80,160,80), 'bgo_tree':(0,80,0),
        'grass':(130,100,60), 'sand':(200,170,80), 'dirt':(120,80,40),
        'stone':(110,110,110), 'ice':(130,190,230), 'bridge':(130,80,30),
        'mushroom_platform':(170,80,170), 'pswitch':(60,60,170),
        'slope_left':(180,180,0), 'slope_right':(180,180,0), 'water':(0,100,255),
        'lava':(255,80,0), 'conveyor_left':(100,100,100), 'conveyor_right':(100,100,100),
        'semisolid':(150,150,200),
    },
    'SMW': {
        'background':(110,200,255), 'ground':(200,160,100), 'brick':(210,120,70),
        'question':(255,220,0), 'coin':(255,240,0), 'pipe_vertical':(0,220,80),
        'pipe_horizontal':(0,200,70), 'platform':(180,130,70), 'goomba':(210,120,0),
        'koopa_green':(0,220,80), 'koopa_red':(220,60,60), 'mushroom':(255,50,200),
        'flower':(255,160,0), 'star':(255,240,0), 'bgo_cloud':(240,240,240),
        'bgo_bush':(0,200,80), 'bgo_hill':(120,220,120), 'bgo_tree':(0,160,60),
        'grass':(80,200,80), 'sand':(230,210,120), 'dirt':(170,120,70),
        'stone':(160,160,160), 'ice':(180,230,255), 'bridge':(180,120,50),
        'mushroom_platform':(220,120,220), 'pswitch':(100,100,220),
        'slope_left':(180,180,0), 'slope_right':(180,180,0), 'water':(0,100,255),
        'lava':(255,80,0), 'conveyor_left':(100,100,100), 'conveyor_right':(100,100,100),
        'semisolid':(150,150,200),
    }
}
current_theme = 'SMB1'


# -------------------------
# HELPERS
# -------------------------
def draw_edge(surf, rect, raised=True):
    r = pygame.Rect(rect)
    tl  = SYS_BTN_LIGHT  if raised else SYS_BTN_DK_SHD
    br  = SYS_BTN_DK_SHD if raised else SYS_BTN_LIGHT
    tli = SYS_BTN_FACE    if raised else SYS_BTN_DARK
    bri = SYS_BTN_DARK    if raised else SYS_BTN_FACE
    pygame.draw.line(surf, tl,  r.topleft,    r.topright)
    pygame.draw.line(surf, tl,  r.topleft,    r.bottomleft)
    pygame.draw.line(surf, br,  r.bottomleft, r.bottomright)
    pygame.draw.line(surf, br,  r.topright,   r.bottomright)
    pygame.draw.line(surf, tli, (r.left+1,r.top+1),    (r.right-1,r.top+1))
    pygame.draw.line(surf, tli, (r.left+1,r.top+1),    (r.left+1,r.bottom-1))
    pygame.draw.line(surf, bri, (r.left+1,r.bottom-1), (r.right-1,r.bottom-1))
    pygame.draw.line(surf, bri, (r.right-1,r.top+1),   (r.right-1,r.bottom-1))


def draw_text(surf, text, pos, color=SYS_TEXT, font=FONT, center=False):
    t = font.render(str(text), True, color)
    r = t.get_rect(center=pos) if center else t.get_rect(topleft=pos)
    surf.blit(t, r)


def get_theme_color(name):
    return themes[current_theme].get(name, (128,128,128))


# -------------------------
# ICON DRAWING
# -------------------------
def draw_icon_select(surf, rect, color=SYS_TEXT):
    r = rect.inflate(-6,-6)
    for i in range(0, r.width, 4):
        if (i//4)%2==0:
            pygame.draw.line(surf,color,(r.x+i,r.y),(min(r.x+i+3,r.right),r.y))
            pygame.draw.line(surf,color,(r.x+i,r.bottom),(min(r.x+i+3,r.right),r.bottom))
    for i in range(0, r.height, 4):
        if (i//4)%2==0:
            pygame.draw.line(surf,color,(r.x,r.y+i),(r.x,min(r.y+i+3,r.bottom)))
            pygame.draw.line(surf,color,(r.right,r.y+i),(r.right,min(r.y+i+3,r.bottom)))


def draw_icon_pencil(surf, rect, color=SYS_TEXT):
    cx,cy=rect.center
    pts=[(cx-1,cy+6),(cx+5,cy-3),(cx+3,cy-5),(cx-3,cy+4)]
    pygame.draw.polygon(surf,color,pts,1)
    pygame.draw.line(surf,color,(cx-1,cy+6),(cx-4,cy+8))
    pygame.draw.line(surf,color,(cx-4,cy+8),(cx-2,cy+5))


def draw_icon_eraser(surf, rect, color=SYS_TEXT):
    r=rect.inflate(-8,-8)
    pygame.draw.rect(surf,color,(r.x,r.centery-3,r.width,7),1)
    pygame.draw.line(surf,color,(r.x+r.width//2,r.centery-3),(r.x+r.width//2,r.centery+4))


def draw_icon_fill(surf, rect, color=SYS_TEXT):
    cx,cy=rect.center
    pygame.draw.rect(surf,color,(cx-5,cy-4,8,8),1)
    pygame.draw.rect(surf,color,(cx-4,cy-3,6,6))
    pygame.draw.circle(surf,color,(cx+5,cy+4),2)


def draw_icon_new(surf, rect, color=SYS_TEXT):
    r=rect.inflate(-8,-6); fold=5
    pts=[(r.x,r.y),(r.right-fold,r.y),(r.right,r.y+fold),(r.right,r.bottom),(r.x,r.bottom)]
    pygame.draw.polygon(surf,color,pts,1)
    pygame.draw.line(surf,color,(r.right-fold,r.y),(r.right-fold,r.y+fold))
    pygame.draw.line(surf,color,(r.right-fold,r.y+fold),(r.right,r.y+fold))


def draw_icon_open(surf, rect, color=SYS_TEXT):
    cx,cy=rect.center
    pygame.draw.rect(surf,color,(cx-7,cy-2,14,9),1)
    pygame.draw.rect(surf,color,(cx-7,cy-5,6,4),1)


def draw_icon_save(surf, rect, color=SYS_TEXT):
    r=rect.inflate(-8,-6)
    pygame.draw.rect(surf,color,r,1)
    pygame.draw.rect(surf,SYS_BTN_FACE,(r.x+2,r.y+2,r.width-4,r.height//2-2))
    pygame.draw.rect(surf,color,(r.x+5,r.y+2,r.width-10,r.height//2-2),1)
    pygame.draw.rect(surf,color,(r.x+r.width//3,r.bottom-5,r.width//3,5))


def draw_icon_undo(surf, rect, color=SYS_TEXT):
    cx,cy=rect.center
    pygame.draw.arc(surf,color,(cx-6,cy-4,12,10),math.pi*0.3,math.pi*1.1,2)
    pygame.draw.polygon(surf,color,[(cx-6,cy-4),(cx-9,cy),(cx-3,cy-1)])


def draw_icon_redo(surf, rect, color=SYS_TEXT):
    cx,cy=rect.center
    pygame.draw.arc(surf,color,(cx-6,cy-4,12,10),math.pi*1.9,math.pi*0.7+math.pi*2,2)
    pygame.draw.polygon(surf,color,[(cx+6,cy-4),(cx+9,cy),(cx+3,cy-1)])


def draw_icon_play(surf, rect, color=SYS_TEXT):
    cx,cy=rect.center
    pygame.draw.polygon(surf,color,[(cx-4,cy-6),(cx-4,cy+6),(cx+6,cy)])


def draw_icon_props(surf, rect, color=SYS_TEXT):
    cx,cy=rect.center
    draw_text(surf,"i",(cx,cy),color,FONT_SMALL,True)
    pygame.draw.circle(surf,color,(cx,cy-5),2)


def draw_icon_grid(surf, rect, color=SYS_TEXT):
    r=rect.inflate(-6,-6)
    for i in range(0,r.width+1,r.width//2):
        pygame.draw.line(surf,color,(r.x+i,r.y),(r.x+i,r.bottom))
    for i in range(0,r.height+1,r.height//2):
        pygame.draw.line(surf,color,(r.x,r.y+i),(r.right,r.y+i))


def draw_icon_zoom_in(surf, rect, color=SYS_TEXT):
    cx,cy=rect.center
    pygame.draw.circle(surf,color,(cx-2,cy-2),5,1)
    pygame.draw.line(surf,color,(cx+2,cy+2),(cx+6,cy+6),2)
    pygame.draw.line(surf,color,(cx-4,cy-2),(cx,cy-2),1)
    pygame.draw.line(surf,color,(cx-2,cy-4),(cx-2,cy),1)


def draw_icon_zoom_out(surf, rect, color=SYS_TEXT):
    cx,cy=rect.center
    pygame.draw.circle(surf,color,(cx-2,cy-2),5,1)
    pygame.draw.line(surf,color,(cx+2,cy+2),(cx+6,cy+6),2)
    pygame.draw.line(surf,color,(cx-4,cy-2),(cx,cy-2),1)


def draw_icon_layer(surf, rect, color=SYS_TEXT):
    r=rect.inflate(-6,-6)
    for i in range(3):
        y=r.y+i*4
        pygame.draw.rect(surf,color,(r.x,y,r.width,4),1)


def draw_icon_event(surf, rect, color=SYS_TEXT):
    cx,cy = rect.center
    pygame.draw.circle(surf,color,(cx-4,cy-4),2)
    pygame.draw.circle(surf,color,(cx+4,cy-4),2)
    pygame.draw.arc(surf,color,(cx-6,cy,12,8),0,math.pi,2)


ICON_FNS = {
    'select':draw_icon_select, 'pencil':draw_icon_pencil, 'eraser':draw_icon_eraser,
    'fill':draw_icon_fill, 'new':draw_icon_new, 'open':draw_icon_open, 'save':draw_icon_save,
    'undo':draw_icon_undo, 'redo':draw_icon_redo, 'play':draw_icon_play, 'props':draw_icon_props,
    'grid':draw_icon_grid, 'zoom_in':draw_icon_zoom_in, 'zoom_out':draw_icon_zoom_out,
    'layer':draw_icon_layer, 'event':draw_icon_event,
}


# -------------------------
# DIALOG CLASSES (advanced)
# -------------------------
class Dialog:
    def __init__(self, screen, title, w, h):
        self.screen = screen
        self.title  = title
        self.w, self.h = w, h
        self.x = (WINDOW_WIDTH - w) // 2
        self.y = (WINDOW_HEIGHT - h) // 2
        self.rect = pygame.Rect(self.x, self.y, w, h)
        self.done = False
        self.result = None
        self._overlay = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        self._overlay.fill((0,0,0,100))

    def _draw_frame(self):
        self.screen.blit(self._overlay,(0,0))
        pygame.draw.rect(self.screen, SYS_BTN_FACE, self.rect)
        draw_edge(self.screen, self.rect, raised=True)
        title_r = pygame.Rect(self.x+2, self.y+2, self.w-4, 20)
        pygame.draw.rect(self.screen, SYS_HIGHLIGHT, title_r)
        draw_text(self.screen, self.title, (title_r.x+4, title_r.y+3), WHITE, FONT_SMALL)
        xr = pygame.Rect(title_r.right-18, title_r.y+1, 16, 16)
        pygame.draw.rect(self.screen, SYS_BTN_FACE, xr)
        draw_edge(self.screen, xr, raised=True)
        draw_text(self.screen, "X", xr.center, BLACK, FONT_SMALL, True)
        return title_r, xr

    def run(self):
        clock = pygame.time.Clock()
        while not self.done:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.done=True; self.result=None
                self.handle_event(event)
            self.draw()
            pygame.display.flip()
            clock.tick(60)
        return self.result

    def handle_event(self, event):
        pass

    def draw(self):
        self._draw_frame()


class MessageBox(Dialog):
    def __init__(self, screen, title, message, buttons=("OK",)):
        lines = message.split('\n')
        w = max(300, max(FONT_SMALL.size(l)[0] for l in lines)+60)
        h = 80 + len(lines)*18 + 40
        super().__init__(screen, title, w, h)
        self.message = message
        self.buttons = buttons

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button==1:
            by = self.h - 40
            bw = 70; gap = 10
            total = len(self.buttons)*(bw+gap)-gap
            bstart = (self.w - total)//2
            for i,b in enumerate(self.buttons):
                r = pygame.Rect(self.x+bstart+i*(bw+gap), self.y+by, bw, 24)
                if r.collidepoint(event.pos):
                    self.result=b; self.done=True

    def draw(self):
        self._draw_frame()
        lines = self.message.split('\n')
        for i,l in enumerate(lines):
            draw_text(self.screen, l, (self.x+20, self.y+34+i*18), SYS_TEXT, FONT_SMALL)
        by=self.h-40; bw=70; gap=10
        total=len(self.buttons)*(bw+gap)-gap
        bstart=(self.w-total)//2
        for i,b in enumerate(self.buttons):
            r=pygame.Rect(self.x+bstart+i*(bw+gap),self.y+by,bw,24)
            pygame.draw.rect(self.screen,SYS_BTN_FACE,r)
            draw_edge(self.screen,r,raised=True)
            draw_text(self.screen,b,r.center,SYS_TEXT,FONT_SMALL,True)


class InputDialog(Dialog):
    def __init__(self, screen, title, prompt, default=""):
        super().__init__(screen, title, 340, 120)
        self.prompt  = prompt
        self.value   = default
        self.cursor  = len(default)

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_RETURN:
                self.result=self.value; self.done=True
            elif event.key == pygame.K_ESCAPE:
                self.done=True
            elif event.key == pygame.K_BACKSPACE and self.cursor>0:
                self.value=self.value[:self.cursor-1]+self.value[self.cursor:]
                self.cursor-=1
            elif event.key == pygame.K_LEFT:
                self.cursor=max(0,self.cursor-1)
            elif event.key == pygame.K_RIGHT:
                self.cursor=min(len(self.value),self.cursor+1)
            elif event.unicode and event.unicode.isprintable():
                self.value=self.value[:self.cursor]+event.unicode+self.value[self.cursor:]
                self.cursor+=1
        if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            ok=pygame.Rect(self.x+self.w-170,self.y+86,70,24)
            cn=pygame.Rect(self.x+self.w-90, self.y+86,70,24)
            if ok.collidepoint(event.pos): self.result=self.value; self.done=True
            if cn.collidepoint(event.pos): self.done=True

    def draw(self):
        self._draw_frame()
        draw_text(self.screen, self.prompt, (self.x+14,self.y+34), SYS_TEXT, FONT_SMALL)
        ir=pygame.Rect(self.x+14,self.y+52,self.w-28,22)
        pygame.draw.rect(self.screen,SYS_WINDOW,ir)
        draw_edge(self.screen,ir,raised=False)
        draw_text(self.screen,self.value,(ir.x+4,ir.y+4),SYS_TEXT,FONT_SMALL)
        if pygame.time.get_ticks()%1000<500:
            cx=ir.x+4+FONT_SMALL.size(self.value[:self.cursor])[0]
            pygame.draw.line(self.screen,BLACK,(cx,ir.y+3),(cx,ir.y+18),1)
        for i,(lbl,bx) in enumerate([("OK",self.w-170),("Cancel",self.w-90)]):
            r=pygame.Rect(self.x+bx,self.y+86,70,24)
            pygame.draw.rect(self.screen,SYS_BTN_FACE,r)
            draw_edge(self.screen,r,raised=True)
            draw_text(self.screen,lbl,r.center,SYS_TEXT,FONT_SMALL,True)


class PropertiesDialog(Dialog):
    def __init__(self, screen, level):
        super().__init__(screen, "Level Properties", 420, 380)
        self.level = level
        self.section = level.current_section()
        self.fields = {
            'name': level.name, 'author': level.author, 'descr': level.description,
            'width': str(self.section.width // GRID_SIZE),
            'height': str(self.section.height // GRID_SIZE),
            'time_limit': str(level.time_limit),
            'lives': str(level.initial_lives), 'coins': str(level.initial_coins),
            'max_coins': str(level.max_coins),
        }
        self.active_field = None
        self.cursors = {k: len(v) for k, v in self.fields.items()}
        self.theme_sel = current_theme

    def _field_rect(self, fy):
        return pygame.Rect(self.x + 150, self.y + fy, 250, 18)

    def handle_event(self, event):
        labels = [('name', 'Level Name:', 50), ('author', 'Author:', 72), ('descr', 'Description:', 94),
                  ('width', 'Width (tiles):', 122), ('height', 'Height (tiles):', 142),
                  ('time_limit', 'Time Limit:', 162), ('lives', 'Lives:', 182),
                  ('coins', 'Start Coins:', 202), ('max_coins', 'Max Coins:', 222)]
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.active_field = None
            for key, _, fy in labels:
                if self._field_rect(fy).collidepoint(event.pos):
                    self.active_field = key
            bgs = [(92, 148, 252), (0, 0, 40), (0, 0, 0), (255, 140, 60), (30, 20, 10), (0, 80, 160)]
            for i, col in enumerate(bgs):
                r = pygame.Rect(self.x + 10 + i * 65, self.y + 262, 62, 18)
                if r.collidepoint(event.pos):
                    self.section.bg_color = col
            for i, tn in enumerate(themes.keys()):
                r = pygame.Rect(self.x + 10 + i * 90, self.y + 308, 84, 20)
                if r.collidepoint(event.pos):
                    self.theme_sel = tn
            ok = pygame.Rect(self.x + self.w - 170, self.y + self.h - 40, 70, 26)
            cn = pygame.Rect(self.x + self.w - 90, self.y + self.h - 40, 70, 26)
            if ok.collidepoint(event.pos):
                self._apply()
                self.result = 'ok'
                self.done = True
            if cn.collidepoint(event.pos):
                self.done = True
        if event.type == pygame.KEYDOWN and self.active_field:
            k = self.active_field
            v = self.fields[k]
            c = self.cursors[k]
            if event.key == pygame.K_RETURN:
                self.active_field = None
            elif event.key == pygame.K_BACKSPACE and c > 0:
                self.fields[k] = v[:c-1] + v[c:]
                self.cursors[k] = c - 1
            elif event.key == pygame.K_LEFT:
                self.cursors[k] = max(0, c - 1)
            elif event.key == pygame.K_RIGHT:
                self.cursors[k] = min(len(v), c + 1)
            elif event.unicode and event.unicode.isprintable():
                self.fields[k] = v[:c] + event.unicode + v[c:]
                self.cursors[k] = c + 1

    def _apply(self):
        global current_theme
        self.level.name = self.fields['name']
        self.level.author = self.fields['author']
        self.level.description = self.fields['descr']
        try:
            nw = max(20, int(self.fields['width']))
            nh = max(10, int(self.fields['height']))
            self.section.width = nw * GRID_SIZE
            self.section.height = nh * GRID_SIZE
        except:
            pass
        try:
            self.level.time_limit = max(0, int(self.fields['time_limit']))
            self.level.initial_lives = max(0, int(self.fields['lives']))
            self.level.initial_coins = max(0, int(self.fields['coins']))
            self.level.max_coins = max(0, int(self.fields['max_coins']))
        except:
            pass
        current_theme = self.theme_sel

    def draw(self):
        self._draw_frame()
        labels = [('name', 'Level Name:', 50), ('author', 'Author:', 72), ('descr', 'Description:', 94),
                  ('width', 'Width (tiles):', 122), ('height', 'Height (tiles):', 142),
                  ('time_limit', 'Time Limit:', 162), ('lives', 'Lives:', 182),
                  ('coins', 'Start Coins:', 202), ('max_coins', 'Max Coins:', 222)]
        for key, lbl, fy in labels:
            draw_text(self.screen, lbl, (self.x + 10, self.y + fy + 1), SYS_TEXT, FONT_SMALL)
            ir = self._field_rect(fy)
            pygame.draw.rect(self.screen, SYS_WINDOW, ir)
            draw_edge(self.screen, ir, raised=False)
            v = self.fields[key]
            draw_text(self.screen, v, (ir.x + 3, ir.y + 2), SYS_TEXT, FONT_SMALL)
            if self.active_field == key and pygame.time.get_ticks() % 1000 < 500:
                cx = ir.x + 3 + FONT_SMALL.size(v[:self.cursors[key]])[0]
                pygame.draw.line(self.screen, BLACK, (cx, ir.y + 1), (cx, ir.y + 16))
        draw_text(self.screen, "Background:", (self.x + 10, self.y + 246), SYS_TEXT, FONT_SMALL)
        bgs = [(92, 148, 252), (0, 0, 40), (0, 0, 0), (255, 140, 60), (30, 20, 10), (0, 80, 160)]
        names = ['Sky', 'Night', 'Black', 'Sunset', 'Cave', 'Water']
        for i, col in enumerate(bgs):
            r = pygame.Rect(self.x + 10 + i * 65, self.y + 262, 62, 18)
            pygame.draw.rect(self.screen, col, r)
            draw_edge(self.screen, r, raised=self.section.bg_color != col)
            draw_text(self.screen, names[i][:7], (r.x + 2, r.y + 2),
                      (255, 255, 255) if sum(col) < 300 else BLACK, FONT_SMALL)
        draw_text(self.screen, "Theme:", (self.x + 10, self.y + 292), SYS_TEXT, FONT_SMALL)
        for i, tn in enumerate(themes.keys()):
            r = pygame.Rect(self.x + 10 + i * 90, self.y + 308, 84, 20)
            sel = (tn == self.theme_sel)
            pygame.draw.rect(self.screen, SYS_HIGHLIGHT if sel else SYS_BTN_FACE, r)
            draw_edge(self.screen, r, raised=not sel)
            draw_text(self.screen, tn, r.center, WHITE if sel else SYS_TEXT, FONT_SMALL, True)
        for lbl, bx in [("OK", self.w - 170), ("Cancel", self.w - 90)]:
            r = pygame.Rect(self.x + bx, self.y + self.h - 40, 70, 26)
            pygame.draw.rect(self.screen, SYS_BTN_FACE, r)
            draw_edge(self.screen, r, raised=True)
            draw_text(self.screen, lbl, r.center, SYS_TEXT, FONT_SMALL, True)


class LayerDialog(Dialog):
    def __init__(self, screen, section):
        super().__init__(screen, "Layer Manager", 340, 320)
        self.section = section
        self.sel = section.current_layer_idx
        self.new_name = section.layers[self.sel].name if section.layers else ""
        self.cursor = len(self.new_name)

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for i, layer in enumerate(self.section.layers):
                r = pygame.Rect(self.x + 10, self.y + 36 + i * 22, self.w - 20, 20)
                if r.collidepoint(event.pos):
                    self.sel = i
                    self.new_name = layer.name
                    self.cursor = len(self.new_name)
                eye_r = pygame.Rect(r.right - 18, r.y + 2, 14, 16)
                if eye_r.collidepoint(event.pos):
                    layer.visible = not layer.visible
            add_r = pygame.Rect(self.x + 10, self.y + self.h - 82, 90, 24)
            del_r = pygame.Rect(self.x + 110, self.y + self.h - 82, 90, 24)
            ren_r = pygame.Rect(self.x + 210, self.y + self.h - 82, 100, 24)
            ok_r = pygame.Rect(self.x + self.w - 170, self.y + self.h - 46, 70, 26)
            cl_r = pygame.Rect(self.x + self.w - 90, self.y + self.h - 46, 70, 26)
            if add_r.collidepoint(event.pos):
                name = InputDialog(self.screen, "New Layer", "Layer name:", f"Layer {len(self.section.layers) + 1}").run()
                if name:
                    self.section.layers.append(Layer(name))
            if del_r.collidepoint(event.pos) and len(self.section.layers) > 1:
                self.section.layers.pop(self.sel)
                self.sel = max(0, self.sel - 1)
                self.section.current_layer_idx = self.sel
            if ren_r.collidepoint(event.pos) and self.section.layers:
                self.section.layers[self.sel].name = self.new_name
            if ok_r.collidepoint(event.pos):
                self.section.current_layer_idx = self.sel
                self.result = 'ok'
                self.done = True
            if cl_r.collidepoint(event.pos):
                self.done = True
        if event.type == pygame.KEYDOWN:
            v = self.new_name
            c = self.cursor
            if event.key == pygame.K_BACKSPACE and c > 0:
                self.new_name = v[:c-1] + v[c:]
                self.cursor = c - 1
            elif event.key == pygame.K_LEFT:
                self.cursor = max(0, c - 1)
            elif event.key == pygame.K_RIGHT:
                self.cursor = min(len(v), c + 1)
            elif event.unicode and event.unicode.isprintable():
                self.new_name = v[:c] + event.unicode + v[c:]
                self.cursor = c + 1

    def draw(self):
        self._draw_frame()
        draw_text(self.screen, "Layers:", (self.x + 14, self.y + 24), SYS_TEXT, FONT_SMALL)
        for i, layer in enumerate(self.section.layers):
            r = pygame.Rect(self.x + 10, self.y + 36 + i * 22, self.w - 20, 20)
            bg = SYS_HIGHLIGHT if i == self.sel else SYS_WINDOW
            pygame.draw.rect(self.screen, bg, r)
            draw_edge(self.screen, r, raised=False)
            draw_text(self.screen, layer.name, (r.x + 4, r.y + 3), WHITE if i == self.sel else SYS_TEXT, FONT_SMALL)
            eye = GREEN if layer.visible else RED
            eye_r = pygame.Rect(r.right - 18, r.y + 2, 14, 16)
            pygame.draw.rect(self.screen, eye, eye_r)
            lock = GRAY if layer.locked else SYS_BTN_FACE
            pygame.draw.rect(self.screen, lock, (r.right - 34, r.y + 2, 12, 16))
            draw_text(self.screen, "L" if layer.locked else "", (r.right - 32, r.y + 4), WHITE, FONT_SMALL)
        draw_text(self.screen, "Name:", (self.x + 10, self.y + self.h - 110), SYS_TEXT, FONT_SMALL)
        ir = pygame.Rect(self.x + 56, self.y + self.h - 112, self.w - 70, 20)
        pygame.draw.rect(self.screen, SYS_WINDOW, ir)
        draw_edge(self.screen, ir, raised=False)
        draw_text(self.screen, self.new_name, (ir.x + 4, ir.y + 3), SYS_TEXT, FONT_SMALL)
        if pygame.time.get_ticks() % 1000 < 500:
            cx = ir.x + 4 + FONT_SMALL.size(self.new_name[:self.cursor])[0]
            pygame.draw.line(self.screen, BLACK, (cx, ir.y + 2), (cx, ir.y + 16))
        for lbl, bx, bw in [("Add", 10, 90), ("Delete", 110, 90), ("Rename", 210, 100)]:
            r = pygame.Rect(self.x + bx, self.y + self.h - 82, bw, 24)
            pygame.draw.rect(self.screen, SYS_BTN_FACE, r)
            draw_edge(self.screen, r, raised=True)
            draw_text(self.screen, lbl, r.center, SYS_TEXT, FONT_SMALL, True)
        for lbl, bx in [("OK", self.w - 170), ("Close", self.w - 90)]:
            r = pygame.Rect(self.x + bx, self.y + self.h - 46, 70, 26)
            pygame.draw.rect(self.screen, SYS_BTN_FACE, r)
            draw_edge(self.screen, r, raised=True)
            draw_text(self.screen, lbl, r.center, SYS_TEXT, FONT_SMALL, True)


EVENT_ACTION_TYPES = [
    ("Trigger Event", "trigger"),
    ("Show Text", "text"),
    ("Play Sound", "sound"),
    ("End Level", "endlevel"),
    ("Move Layer", "movelayer"),
    ("Toggle Layer", "toggle"),
    ("Set Background", "setbg"),
    ("Set Music", "setmusic"),
    ("Teleport Player", "teleport"),
    ("Kill All NPCs", "killallnpcs"),
    ("Remove Layer", "removelayer"),
    ("Change Section", "changesection"),
]


class EventDialog(Dialog):
    def __init__(self, screen, level):
        super().__init__(screen, "Event Editor", 640, 460)
        self.level = level
        self.section = level.current_section()
        self.events = self.section.events
        self.sel = 0 if self.events else -1
        self.scroll = 0
        self.action_scroll = 0

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            list_area = pygame.Rect(self.x + 10, self.y + 32, 200, 340)
            for i, ev in enumerate(self.events):
                r = pygame.Rect(list_area.x, list_area.y + (i - self.scroll) * 20, 196, 18)
                if r.collidepoint(event.pos) and list_area.y <= r.y < list_area.bottom:
                    self.sel = i
            add_r = pygame.Rect(self.x + 10, self.y + self.h - 42, 70, 26)
            del_r = pygame.Rect(self.x + 86, self.y + self.h - 42, 70, 26)
            addact_r = pygame.Rect(self.x + 220, self.y + self.h - 42, 100, 26)
            delact_r = pygame.Rect(self.x + 326, self.y + self.h - 42, 100, 26)
            ok_r = pygame.Rect(self.x + self.w - 90, self.y + self.h - 42, 70, 26)
            if add_r.collidepoint(event.pos):
                nid = max((e.id for e in self.events), default=-1) + 1
                self.events.append(Event(f"Event {nid}", str(nid), eid=nid))
                self.sel = len(self.events) - 1
            if del_r.collidepoint(event.pos) and 0 <= self.sel < len(self.events):
                self.events.pop(self.sel)
                self.sel = min(self.sel, len(self.events) - 1)
            if addact_r.collidepoint(event.pos) and 0 <= self.sel < len(self.events):
                ev = self.events[self.sel]
                idx = min(self.action_scroll, len(EVENT_ACTION_TYPES) - 1)
                atype = EVENT_ACTION_TYPES[idx][1]
                action = {"type": atype}
                if atype == "trigger":
                    action["event"] = "0"
                    action["delay"] = "0"
                elif atype == "text":
                    action["text"] = "Message"
                elif atype == "sound":
                    action["id"] = "0"
                elif atype == "endlevel":
                    action["exit"] = "0"
                elif atype == "movelayer":
                    action["layer"] = "Default"
                    action["speed"] = "1"
                    action["targetX"] = "0"
                    action["targetY"] = "0"
                elif atype == "toggle":
                    action["layer"] = "Default"
                    action["show"] = "1"
                elif atype == "setbg":
                    action["type"] = "0"
                    action["img"] = ""
                elif atype == "setmusic":
                    action["id"] = "0"
                    action["file"] = ""
                elif atype == "teleport":
                    action["x"] = "0"
                    action["y"] = "0"
                    action["type"] = "0"
                elif atype == "removelayer":
                    action["layer"] = "Default"
                elif atype == "changesection":
                    action["id"] = "0"
                ev.actions.append(action)
            if delact_r.collidepoint(event.pos) and 0 <= self.sel < len(self.events):
                ev = self.events[self.sel]
                if ev.actions:
                    ev.actions.pop()
            if ok_r.collidepoint(event.pos):
                self.done = True
            if 0 <= self.sel < len(self.events):
                ev = self.events[self.sel]
                name_r = pygame.Rect(self.x + 220, self.y + 36, 390, 18)
                msg_r = pygame.Rect(self.x + 220, self.y + 58, 390, 18)
                if name_r.collidepoint(event.pos):
                    res = InputDialog(self.screen, "Event Name", "Name:", ev.name).run()
                    if res is not None:
                        ev.name = res
                if msg_r.collidepoint(event.pos):
                    res = InputDialog(self.screen, "Event Message", "Message:", ev.msg).run()
                    if res is not None:
                        ev.msg = res
                ay = 90
                for ai, act in enumerate(ev.actions):
                    if ay > self.y + self.h - 60:
                        break
                    ar = pygame.Rect(self.x + 220, ay, 390, 16)
                    if ar.collidepoint(event.pos):
                        self._edit_action(ev, ai)
                    ay += 18
        if event.type == pygame.MOUSEWHEEL:
            mx, my = pygame.mouse.get_pos()
            list_area = pygame.Rect(self.x + 10, self.y + 32, 200, 340)
            if list_area.collidepoint(mx, my):
                self.scroll = max(0, min(self.scroll - event.y, max(0, len(self.events) - 16)))
            type_area = pygame.Rect(self.x + 220, self.y + self.h - 42, 100, 26)
            if type_area.inflate(200, 0).collidepoint(mx, my):
                self.action_scroll = max(0, min(self.action_scroll - event.y, len(EVENT_ACTION_TYPES) - 1))

    def _edit_action(self, ev, ai):
        act = ev.actions[ai]
        atype = act["type"]
        if atype == "trigger":
            res = InputDialog(self.screen, "Trigger Event", "Event ID:", act.get("event", "0")).run()
            if res is not None:
                act["event"] = res
        elif atype == "text":
            res = InputDialog(self.screen, "Show Text", "Text:", act.get("text", "")).run()
            if res is not None:
                act["text"] = res
        elif atype == "sound":
            res = InputDialog(self.screen, "Play Sound", "Sound ID:", act.get("id", "0")).run()
            if res is not None:
                act["id"] = res
        elif atype == "endlevel":
            res = InputDialog(self.screen, "End Level", "Exit code:", act.get("exit", "0")).run()
            if res is not None:
                act["exit"] = res
        elif atype == "movelayer":
            res = InputDialog(self.screen, "Move Layer", "Layer name:", act.get("layer", "Default")).run()
            if res is not None:
                act["layer"] = res
        elif atype == "toggle":
            res = InputDialog(self.screen, "Toggle Layer", "Layer name:", act.get("layer", "Default")).run()
            if res is not None:
                act["layer"] = res
        elif atype == "teleport":
            res = InputDialog(self.screen, "Teleport", "X,Y:", f"{act.get('x', '0')},{act.get('y', '0')}").run()
            if res is not None:
                parts = res.split(',')
                if len(parts) >= 2:
                    act["x"] = parts[0].strip()
                    act["y"] = parts[1].strip()
        elif atype == "removelayer":
            res = InputDialog(self.screen, "Remove Layer", "Layer name:", act.get("layer", "Default")).run()
            if res is not None:
                act["layer"] = res
        elif atype == "changesection":
            res = InputDialog(self.screen, "Change Section", "Section ID:", act.get("id", "0")).run()
            if res is not None:
                act["id"] = res

    def draw(self):
        self._draw_frame()
        draw_text(self.screen, "Events:", (self.x + 14, self.y + 26), SYS_TEXT, FONT_SMALL)
        list_area = pygame.Rect(self.x + 10, self.y + 32, 200, 340)
        pygame.draw.rect(self.screen, SYS_WINDOW, list_area)
        draw_edge(self.screen, list_area, raised=False)
        old_clip = self.screen.get_clip()
        self.screen.set_clip(list_area)
        for i, ev in enumerate(self.events):
            r = pygame.Rect(list_area.x, list_area.y + (i - self.scroll) * 20, 196, 18)
            if r.bottom < list_area.top or r.top > list_area.bottom:
                continue
            bg = SYS_HIGHLIGHT if i == self.sel else SYS_WINDOW
            pygame.draw.rect(self.screen, bg, r)
            col = WHITE if i == self.sel else SYS_TEXT
            draw_text(self.screen, f"[{ev.id}] {ev.name}", (r.x + 3, r.y + 2), col, FONT_SMALL)
        self.screen.set_clip(old_clip)
        if 0 <= self.sel < len(self.events):
            ev = self.events[self.sel]
            draw_text(self.screen, "Name:", (self.x + 220, self.y + 38), SYS_TEXT, FONT_SMALL)
            name_r = pygame.Rect(self.x + 268, self.y + 36, 342, 18)
            pygame.draw.rect(self.screen, SYS_WINDOW, name_r)
            draw_edge(self.screen, name_r, raised=False)
            draw_text(self.screen, ev.name, (name_r.x + 3, name_r.y + 2), SYS_TEXT, FONT_SMALL)
            draw_text(self.screen, "Msg:", (self.x + 220, self.y + 60), SYS_TEXT, FONT_SMALL)
            msg_r = pygame.Rect(self.x + 254, self.y + 58, 356, 18)
            pygame.draw.rect(self.screen, SYS_WINDOW, msg_r)
            draw_edge(self.screen, msg_r, raised=False)
            msg_display = ev.msg[:50] + "..." if len(ev.msg) > 50 else ev.msg
            draw_text(self.screen, msg_display, (msg_r.x + 3, msg_r.y + 2), SYS_TEXT, FONT_SMALL)
            draw_text(self.screen, "Actions:", (self.x + 220, self.y + 80), SYS_TEXT, FONT_SMALL)
            ay = 96
            for ai, act in enumerate(ev.actions):
                if ay > self.y + self.h - 60:
                    draw_text(self.screen, "...", (self.x + 220, ay), GRAY, FONT_SMALL)
                    break
                desc = self._describe_action(act)
                draw_text(self.screen, f"{ai + 1}. {desc}", (self.x + 224, ay), SYS_TEXT, FONT_SMALL)
                ay += 18
        for lbl, bx, bw in [("Add Event", 10, 70), ("Del Event", 86, 70),
                             (f"+ {EVENT_ACTION_TYPES[self.action_scroll][0]}", 220, 100),
                             ("- Action", 326, 100)]:
            r = pygame.Rect(self.x + bx, self.y + self.h - 42, bw, 26)
            pygame.draw.rect(self.screen, SYS_BTN_FACE, r)
            draw_edge(self.screen, r, raised=True)
            draw_text(self.screen, lbl, r.center, SYS_TEXT, FONT_SMALL, True)
        ok_r = pygame.Rect(self.x + self.w - 90, self.y + self.h - 42, 70, 26)
        pygame.draw.rect(self.screen, SYS_BTN_FACE, ok_r)
        draw_edge(self.screen, ok_r, raised=True)
        draw_text(self.screen, "Close", ok_r.center, SYS_TEXT, FONT_SMALL, True)

    def _describe_action(self, act):
        t = act.get("type", "?")
        if t == "trigger":
            return f"Trigger event {act.get('event', '?')} delay={act.get('delay', '0')}"
        if t == "text":
            return f"Text: {act.get('text', '')[:30]}"
        if t == "sound":
            return f"Sound ID {act.get('id', '?')}"
        if t == "endlevel":
            return f"End level exit={act.get('exit', '?')}"
        if t == "movelayer":
            return f"Move layer '{act.get('layer', '?')}'"
        if t == "toggle":
            return f"Toggle layer '{act.get('layer', '?')}' show={act.get('show', '?')}"
        if t == "setbg":
            return f"Set BG type={act.get('type', '?')}"
        if t == "setmusic":
            return f"Set music ID {act.get('id', '?')}"
        if t == "teleport":
            return f"Teleport to ({act.get('x', '?')},{act.get('y', '?')})"
        if t == "killallnpcs":
            return "Kill all NPCs"
        if t == "removelayer":
            return f"Remove layer '{act.get('layer', '?')}'"
        if t == "changesection":
            return f"Change to section {act.get('id', '?')}"
        return t


WARP_STYLES = ["Pipe", "Door", "Portal"]
WARP_TYPES = ["Instant", "Pipe", "Door"]
WARP_DIRS = ["Up", "Down", "Left", "Right"]


class WarpDialog(Dialog):
    def __init__(self, screen, level):
        super().__init__(screen, "Warp Editor", 640, 440)
        self.level = level
        self.section = level.current_section()
        self.warps = self.section.warps
        self.sel = 0 if self.warps else -1
        self.scroll = 0

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            list_area = pygame.Rect(self.x + 10, self.y + 32, 200, 340)
            for i, w in enumerate(self.warps):
                r = pygame.Rect(list_area.x, list_area.y + (i - self.scroll) * 20, 196, 18)
                if r.collidepoint(event.pos) and list_area.y <= r.y < list_area.bottom:
                    self.sel = i
            add_r = pygame.Rect(self.x + 10, self.y + self.h - 42, 70, 26)
            del_r = pygame.Rect(self.x + 86, self.y + self.h - 42, 70, 26)
            ok_r = pygame.Rect(self.x + self.w - 90, self.y + self.h - 42, 70, 26)
            if add_r.collidepoint(event.pos):
                nid = max((w.id for w in self.warps), default=-1) + 1
                self.warps.append(Warp(id=nid))
                self.sel = len(self.warps) - 1
            if del_r.collidepoint(event.pos) and 0 <= self.sel < len(self.warps):
                self.warps.pop(self.sel)
                self.sel = min(self.sel, len(self.warps) - 1)
            if ok_r.collidepoint(event.pos):
                self.done = True
            if 0 <= self.sel < len(self.warps):
                w = self.warps[self.sel]
                fields = [
                    (self.y + 36, "Entrance X:", "ix"), (self.y + 58, "Entrance Y:", "iy"),
                    (self.y + 80, "Exit X:", "ox"), (self.y + 102, "Exit Y:", "oy"),
                    (self.y + 124, "Exit W:", "ow"), (self.y + 146, "Exit H:", "oh"),
                    (self.y + 168, "Type:", "warp_type"), (self.y + 190, "In Dir:", "idirect"),
                    (self.y + 212, "Out Dir:", "odirect"), (self.y + 234, "Style:", "style"),
                    (self.y + 256, "Layer:", "layer"), (self.y + 278, "In Layer:", "in_layer"),
                    (self.y + 300, "Out Layer:", "out_layer"),
                ]
                for fy, label, key in fields:
                    val_r = pygame.Rect(self.x + 320, self.y + fy - 2, 300, 18)
                    if val_r.collidepoint(event.pos):
                        cur = str(getattr(w, key, ""))
                        res = InputDialog(self.screen, label, label, cur).run()
                        if res is not None:
                            try:
                                setattr(w, key, int(res))
                            except ValueError:
                                setattr(w, key, res)
        if event.type == pygame.MOUSEWHEEL:
            mx, my = pygame.mouse.get_pos()
            list_area = pygame.Rect(self.x + 10, self.y + 32, 200, 340)
            if list_area.collidepoint(mx, my):
                self.scroll = max(0, min(self.scroll - event.y, max(0, len(self.warps) - 16)))

    def draw(self):
        self._draw_frame()
        draw_text(self.screen, "Warps:", (self.x + 14, self.y + 26), SYS_TEXT, FONT_SMALL)
        list_area = pygame.Rect(self.x + 10, self.y + 32, 200, 340)
        pygame.draw.rect(self.screen, SYS_WINDOW, list_area)
        draw_edge(self.screen, list_area, raised=False)
        old_clip = self.screen.get_clip()
        self.screen.set_clip(list_area)
        for i, w in enumerate(self.warps):
            r = pygame.Rect(list_area.x, list_area.y + (i - self.scroll) * 20, 196, 18)
            if r.bottom < list_area.top or r.top > list_area.bottom:
                continue
            bg = SYS_HIGHLIGHT if i == self.sel else SYS_WINDOW
            pygame.draw.rect(self.screen, bg, r)
            col = WHITE if i == self.sel else SYS_TEXT
            draw_text(self.screen, f"[{w.id}] ({w.ix},{w.iy})->({w.ox},{w.oy})", (r.x + 3, r.y + 2), col, FONT_SMALL)
        self.screen.set_clip(old_clip)
        if 0 <= self.sel < len(self.warps):
            w = self.warps[self.sel]
            fields = [
                (36, "Entrance X:", "ix"), (58, "Entrance Y:", "iy"),
                (80, "Exit X:", "ox"), (102, "Exit Y:", "oy"),
                (124, "Exit W:", "ow"), (146, "Exit H:", "oh"),
                (168, "Type (0=Inst,1=Pipe,2=Door):", "warp_type"),
                (190, "In Dir (0=Up,1=Dn,2=L,3=R):", "idirect"),
                (212, "Out Dir:", "odirect"), (234, "Style:", "style"),
                (256, "Layer:", "layer"), (278, "In Layer:", "in_layer"),
                (300, "Out Layer:", "out_layer"),
            ]
            for fy, label, key in fields:
                draw_text(self.screen, label, (self.x + 220, self.y + fy), SYS_TEXT, FONT_SMALL)
                val_r = pygame.Rect(self.x + 320, self.y + fy - 2, 300, 18)
                pygame.draw.rect(self.screen, SYS_WINDOW, val_r)
                draw_edge(self.screen, val_r, raised=False)
                draw_text(self.screen, str(getattr(w, key, "")), (val_r.x + 3, val_r.y + 2), SYS_TEXT, FONT_SMALL)
        for lbl, bx, bw in [("Add Warp", 10, 70), ("Del Warp", 86, 70)]:
            r = pygame.Rect(self.x + bx, self.y + self.h - 42, bw, 26)
            pygame.draw.rect(self.screen, SYS_BTN_FACE, r)
            draw_edge(self.screen, r, raised=True)
            draw_text(self.screen, lbl, r.center, SYS_TEXT, FONT_SMALL, True)
        ok_r = pygame.Rect(self.x + self.w - 90, self.y + self.h - 42, 70, 26)
        pygame.draw.rect(self.screen, SYS_BTN_FACE, ok_r)
        draw_edge(self.screen, ok_r, raised=True)
        draw_text(self.screen, "Close", ok_r.center, SYS_TEXT, FONT_SMALL, True)


# -------------------------
# DATA STRUCTURES (Full SMBX / Moondust)
# -------------------------
class Event:
    def __init__(self, name="New Event", trigger="0", actions=None, eid=0, msg=""):
        self.name = name
        self.trigger = trigger
        self.actions = actions or []
        self.id = eid
        self.msg = msg


class PhysEnvZone:
    def __init__(self, x=0, y=0, w=800, h=100, env_type=0, zid=0):
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.env_type = env_type
        self.id = zid


class Warp:
    def __init__(self, id=0, ix=0, iy=0, ox=0, oy=0, ow=GRID_SIZE, oh=GRID_SIZE,
                 warp_type=0, idirect=0, odirect=0, style=0,
                 layer="Default", in_layer="Default", out_layer="Default",
                 event_enter="-1", event_exit="-1",
                 origin_section=0, dest_section=0):
        self.id = id
        self.ix = ix
        self.iy = iy
        self.ox = ox
        self.oy = oy
        self.ow = ow
        self.oh = oh
        self.warp_type = warp_type
        self.idirect = idirect
        self.odirect = odirect
        self.style = style
        self.layer = layer
        self.in_layer = in_layer
        self.out_layer = out_layer
        self.event_enter = event_enter
        self.event_exit = event_exit
        self.origin_section = origin_section
        self.dest_section = dest_section


class CharacterStart:
    def __init__(self, cid=0, state=0, x=0, y=0, w=0, h=0, cx=0, cy=0):
        self.id = cid
        self.state = state
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.cx = cx
        self.cy = cy


class GameObject(pygame.sprite.Sprite):
    def __init__(self, x, y, obj_type, layer=0, event_id=-1, flags=0):
        super().__init__()
        self.rect = pygame.Rect(x, y, GRID_SIZE, GRID_SIZE)
        self.layer = layer
        self.obj_type = obj_type
        self.event_id = event_id
        self.flags = flags


class Tile(GameObject):
    def __init__(self, x, y, tile_type, layer=0, event_id=-1, flags=0,
                 event_hit=-1, event_layer_empty=-1, contents=0,
                 contained_npc_id=0, special_data=0, width=GRID_SIZE, height=GRID_SIZE):
        super().__init__(x, y, tile_type, layer, event_id, flags)
        self.tile_type = tile_type
        self.is_solid = self._is_solid()
        self.width = width
        self.height = height
        self.event_hit = event_hit
        self.event_layer_empty = event_layer_empty
        self.contents = contents
        self.contained_npc_id = contained_npc_id
        self.special_data = special_data
        self.update_image()

    def _is_solid(self):
        return self.tile_type not in ['coin', 'water', 'lava']

    def update_image(self):
        w = GRID_SIZE
        h = GRID_SIZE
        color = get_theme_color(self.tile_type)
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        if self.tile_type == 'ground':
            surf.fill(color)
            pygame.draw.rect(surf, (0, 100, 0), (0, 0, w, 4))
            pygame.draw.rect(surf, (0, 80, 0), (0, 2, w, 2))
            for _ in range(12):
                pygame.draw.circle(surf, (80, 60, 30), (random.randint(4, w - 4), random.randint(8, h - 4)), 1)
        elif self.tile_type == 'grass':
            surf.fill(color)
            for i in range(0, w, 4):
                pygame.draw.line(surf, (0, 120, 0), (i + 2, 0), (i, 8), 2)
        elif self.tile_type == 'brick':
            surf.fill(color)
            for i in range(0, w, 8):
                for row in range(4):
                    pygame.draw.rect(surf, (130, 60, 20), (i + 2, 2 + row * 8, 4, 6))
            for row in range(1, 4):
                pygame.draw.line(surf, (100, 50, 20), (0, row * 8), (w, row * 8))
            for x in range(8, w, 16):
                pygame.draw.line(surf, (100, 50, 20), (x, 0), (x, h))
        elif self.tile_type == 'question':
            surf.fill((255, 200, 0))
            pygame.draw.rect(surf, (180, 120, 0), (2, 2, w - 4, h - 4), 2)
            draw_text(surf, "?", (w // 2, h // 2), BLACK, FONT_SMALL, True)
        elif self.tile_type == 'pipe_vertical':
            surf.fill((0, 160, 0))
            pygame.draw.rect(surf, (0, 200, 0), (4, 0, w - 8, h))
            pygame.draw.rect(surf, (0, 220, 0), (0, 0, w, 8))
        elif self.tile_type == 'pipe_horizontal':
            surf.fill((0, 160, 0))
            pygame.draw.rect(surf, (0, 200, 0), (0, 4, w, h - 8))
            pygame.draw.rect(surf, (0, 220, 0), (0, 0, 8, h))
        elif self.tile_type == 'coin':
            surf.fill((0, 0, 0, 0))
            pygame.draw.circle(surf, YELLOW, (w // 2, h // 2), w // 3)
            pygame.draw.circle(surf, (255, 200, 0), (w // 2, h // 2), w // 3 - 2)
        elif self.tile_type == 'slope_left':
            pts = [(0, 0), (w, 0), (0, h)]
            pygame.draw.polygon(surf, color, pts)
            pygame.draw.polygon(surf, BLACK, pts, 1)
        elif self.tile_type == 'slope_right':
            pts = [(0, 0), (w, 0), (w, h)]
            pygame.draw.polygon(surf, color, pts)
            pygame.draw.polygon(surf, BLACK, pts, 1)
        elif self.tile_type == 'water':
            surf.fill((0, 100, 255, 128))
            for i in range(0, w, 4):
                pygame.draw.arc(surf, (100, 150, 255), (i, h // 2, 6, 4), 0, math.pi, 1)
        elif self.tile_type == 'lava':
            surf.fill((255, 80, 0, 128))
            for i in range(0, w, 8):
                pygame.draw.line(surf, (255, 200, 0), (i, h - 4), (i + 4, h - 8), 2)
        elif self.tile_type == 'semisolid':
            surf.fill(color)
            for yy in range(0, h, 4):
                for xx in range(0, w, 8):
                    pygame.draw.rect(surf, (255, 255, 200, 100), (xx, yy, 4, 2))
        else:
            surf.fill(color)
        pygame.draw.rect(surf, (0, 0, 0, 60), surf.get_rect(), 1)
        self.image = surf


class BGO(GameObject):
    def __init__(self, x, y, bgo_type, layer=0, event_id=-1, flags=0,
                 z_layer="Default", sx=64, sy=64):
        super().__init__(x, y, bgo_type, layer, event_id, flags)
        self.bgo_type = bgo_type
        self.z_layer = z_layer
        self.sx = sx
        self.sy = sy
        self.update_image()

    def update_image(self):
        w = GRID_SIZE
        h = GRID_SIZE
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        color = get_theme_color('bgo_' + self.bgo_type) if not self.bgo_type.startswith('bgo_') else get_theme_color(self.bgo_type)
        if self.bgo_type == 'cloud':
            pygame.draw.ellipse(surf, color, (4, 8, w - 8, h - 12))
            pygame.draw.ellipse(surf, color, (0, 12, 16, 16))
            pygame.draw.ellipse(surf, color, (w - 16, 12, 16, 16))
        elif self.bgo_type == 'bush':
            pygame.draw.ellipse(surf, color, (4, 8, w - 8, h - 12))
        elif self.bgo_type == 'hill':
            pygame.draw.polygon(surf, color, [(0, h - 4), (w // 2, 4), (w, h - 4)])
        elif self.bgo_type == 'tree':
            pygame.draw.rect(surf, (100, 60, 20), (w // 2 - 4, h - 8, 8, 8))
            pygame.draw.circle(surf, color, (w // 2, h - 12), 12)
        else:
            pygame.draw.rect(surf, color, (4, 4, w - 8, h - 8))
        self.image = surf


class NPC(GameObject):
    def __init__(self, x, y, npc_type, layer=0, event_id=-1, flags=0,
                 direction=1, special_data=0, npc_type_mode=0,
                 generic_animation=0, face_direction=1,
                 no_fireball_kill=0, no_iceball_kill=0, no_yoshi_eat=0,
                 is_star=0, is_throwable=0, is_grabable=0, is_bombable=0,
                 is_shell_surfer=0, is_not_moving=0, is_stuck_debris=0,
                 speed=1.0, can_be_eaten_by_plant=0, enable_particle_effect=0,
                 is_base_plate=0, is_tangible=1, attach_surface=0,
                 auto_destroy_timer=-1, event_die=-1, event_talk=-1,
                 event_empty_layer=-1):
        super().__init__(x, y, npc_type, layer, event_id, flags)
        self.npc_type = npc_type
        self.direction = direction
        self.special_data = special_data
        self.npc_type_mode = npc_type_mode
        self.generic_animation = generic_animation
        self.face_direction = face_direction
        self.no_fireball_kill = no_fireball_kill
        self.no_iceball_kill = no_iceball_kill
        self.no_yoshi_eat = no_yoshi_eat
        self.is_star = is_star
        self.is_throwable = is_throwable
        self.is_grabable = is_grabable
        self.is_bombable = is_bombable
        self.is_shell_surfer = is_shell_surfer
        self.is_not_moving = is_not_moving
        self.is_stuck_debris = is_stuck_debris
        self.speed = speed
        self.can_be_eaten_by_plant = can_be_eaten_by_plant
        self.enable_particle_effect = enable_particle_effect
        self.is_base_plate = is_base_plate
        self.is_tangible = is_tangible
        self.attach_surface = attach_surface
        self.auto_destroy_timer = auto_destroy_timer
        self.event_die = event_die
        self.event_talk = event_talk
        self.event_empty_layer = event_empty_layer
        self.velocity = pygame.Vector2(direction * (0 if is_not_moving else 1), 0)
        self.state = 'normal'
        self.frame = 0
        self.update_image()

    def update_image(self):
        w = GRID_SIZE
        h = GRID_SIZE
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        color = get_theme_color(self.npc_type)
        if self.npc_type == 'goomba':
            pygame.draw.ellipse(surf, color, (4, 4, w - 8, h - 6))
            pygame.draw.rect(surf, (100, 50, 0), (4, h - 8, w - 8, 4))
            pygame.draw.circle(surf, WHITE, (w // 3, h // 3), 4)
            pygame.draw.circle(surf, WHITE, (w - w // 3, h // 3), 4)
            pygame.draw.circle(surf, BLACK, (w // 3, h // 3), 2)
            pygame.draw.circle(surf, BLACK, (w - w // 3, h // 3), 2)
        elif self.npc_type.startswith('koopa'):
            pygame.draw.rect(surf, color, (4, 4, w - 8, h - 12))
            pygame.draw.circle(surf, color, (w // 2, 8), 8)
            pygame.draw.circle(surf, BLACK, (w // 3, 10), 2)
            pygame.draw.circle(surf, BLACK, (w - w // 3, 10), 2)
        elif self.npc_type == 'mushroom':
            pygame.draw.circle(surf, (255, 0, 0), (w // 2, h // 3), w // 3)
            pygame.draw.rect(surf, (200, 150, 100), (w // 2 - 4, h // 2, 8, h // 2))
        elif self.npc_type == 'flower':
            pygame.draw.circle(surf, (255, 0, 0), (w // 2, h // 2), 10)
            pygame.draw.circle(surf, (255, 255, 0), (w // 2, h // 2 - 2), 4)
            pygame.draw.polygon(surf, GREEN, [(w // 2 - 8, h // 2 + 4), (w // 2, h - 8), (w // 2 + 8, h // 2 + 4)])
        elif self.npc_type == 'star':
            points = []
            for i in range(10):
                angle = i * math.pi * 2 / 10 - math.pi / 2
                r = w // 2 if i % 2 == 0 else w // 3
                points.append((w // 2 + r * math.cos(angle), h // 2 + r * math.sin(angle)))
            pygame.draw.polygon(surf, YELLOW, points)
        else:
            pygame.draw.rect(surf, color, (4, 4, w - 8, h - 8))
            pygame.draw.circle(surf, BLACK, (w // 2, 8), 2)
        self.image = surf

    def update(self, solid_tiles, player, events):
        if not self._is_flying():
            self.velocity.y += GRAVITY
            self.velocity.y = min(self.velocity.y, TERMINAL_VELOCITY)
        self.rect.x += self.velocity.x
        self._collide(solid_tiles, 'x', events)
        self.rect.y += self.velocity.y
        self._collide(solid_tiles, 'y', events)

    def _is_flying(self):
        return self.npc_type in ['lakitu', 'podoboo', 'piranha_fire']

    def _collide(self, tiles, axis, events):
        for t in tiles:
            if self.rect.colliderect(t.rect):
                if axis == 'x':
                    if self.velocity.x > 0:
                        self.rect.right = t.rect.left
                    else:
                        self.rect.left = t.rect.right
                    self.velocity.x *= -1
                elif axis == 'y':
                    if self.velocity.y > 0:
                        self.rect.bottom = t.rect.top
                    else:
                        self.rect.top = t.rect.bottom
                    self.velocity.y = 0
                if t.tile_type == 'lava':
                    self.kill()
                elif t.tile_type == 'water':
                    self.velocity.y *= 0.5


class Player(pygame.sprite.Sprite):
    def __init__(self, x, y):
        super().__init__()
        self.rect = pygame.Rect(x, y, GRID_SIZE, GRID_SIZE)
        self.direction = 1
        self.velocity = pygame.Vector2(0, 0)
        self.on_ground = False
        self.powerup_state = 0
        self.invincible = 0
        self.coins = 0
        self.score = 0
        self.jump_held = False
        self.variable_jump_timer = 0
        self.level_start = (x, y)
        self.update_image()

    def update_image(self):
        w = GRID_SIZE
        h = GRID_SIZE
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        skin = (248, 184, 120)
        red = (229, 37, 37)
        blue = (44, 44, 140)
        brown = (140, 90, 44)
        black = (0, 0, 0)
        white = (255, 255, 255)
        pygame.draw.rect(surf, blue, (10, 16, 12, 12))
        pygame.draw.rect(surf, red, (10, 12, 12, 4))
        pygame.draw.ellipse(surf, skin, (10, 4, 12, 12))
        pygame.draw.rect(surf, red, (8, 2, 16, 6))
        pygame.draw.line(surf, black, (8, 8), (24, 8), 1)
        pygame.draw.circle(surf, white, (14, 10), 2)
        pygame.draw.circle(surf, white, (18, 10), 2)
        pygame.draw.circle(surf, black, (14, 10), 1)
        pygame.draw.circle(surf, black, (18, 10), 1)
        pygame.draw.line(surf, brown, (12, 12), (20, 12), 2)
        pygame.draw.rect(surf, brown, (10, 28, 5, 4))
        pygame.draw.rect(surf, brown, (17, 28, 5, 4))
        pygame.draw.line(surf, blue, (12, 12), (12, 16), 2)
        pygame.draw.line(surf, blue, (20, 12), (20, 16), 2)
        if self.direction < 0:
            surf = pygame.transform.flip(surf, True, False)
        self.image = surf

    def update(self, solid_tiles, npc_group, events):
        keys = pygame.key.get_pressed()
        self.velocity.x = 0
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            self.velocity.x = -MOVE_SPEED
            self.direction = -1
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            self.velocity.x = MOVE_SPEED
            self.direction = 1
        if keys[pygame.K_SPACE]:
            if self.on_ground and not self.jump_held:
                self.velocity.y = JUMP_STRENGTH
                self.on_ground = False
                self.jump_held = True
                self.variable_jump_timer = 8
            elif self.variable_jump_timer > 0 and self.velocity.y < 0:
                self.velocity.y -= 0.5
                self.variable_jump_timer -= 1
        else:
            self.jump_held = False
            self.variable_jump_timer = 0
        self.velocity.y = min(self.velocity.y + GRAVITY, TERMINAL_VELOCITY)
        self.rect.x += self.velocity.x
        self._collide(solid_tiles, 'x', events)
        self.rect.y += self.velocity.y
        self.on_ground = False
        self._collide(solid_tiles, 'y', events)
        for npc in pygame.sprite.spritecollide(self, npc_group, False):
            if not npc.is_tangible:
                continue
            if self.velocity.y > 0 and self.rect.bottom <= npc.rect.centery:
                npc.kill()
                self.velocity.y = JUMP_STRENGTH * 0.7
                self.score += 100
            elif self.invincible <= 0:
                if self.powerup_state > 0:
                    self.powerup_state = 0
                    self.invincible = 120
                    self.update_image()
                else:
                    self.rect.topleft = self.level_start
                    self.score = max(0, self.score - 50)
                    self.coins = 0
                    self.invincible = 60
        if self.invincible > 0:
            self.invincible -= 1

    def _collide(self, tiles, axis, events):
        for t in tiles:
            if self.rect.colliderect(t.rect):
                if t.tile_type == 'lava':
                    self.rect.topleft = self.level_start
                    self.score = max(0, self.score - 50)
                    self.coins = 0
                    self.invincible = 60
                    return
                if t.tile_type == 'water':
                    self.velocity.y *= 0.5
                if t.tile_type == 'pswitch':
                    t.kill()
                if t.tile_type == 'slope_left' and axis == 'y' and self.velocity.y >= 0:
                    # slope_left visual is "/" (up to the right): surface y = h - x
                    off = self.rect.right - t.rect.left
                    if 0 <= off <= GRID_SIZE:
                        self.rect.bottom = t.rect.top + GRID_SIZE - off
                        self.on_ground = True
                        self.velocity.y = 0
                    continue
                if t.tile_type == 'slope_right' and axis == 'y' and self.velocity.y >= 0:
                    # slope_right visual is "\\" (down to the right): surface y = x
                    off = self.rect.left - t.rect.left
                    if 0 <= off <= GRID_SIZE:
                        self.rect.bottom = t.rect.top + off
                        self.on_ground = True
                        self.velocity.y = 0
                    continue
                if axis == 'x':
                    if self.velocity.x > 0:
                        self.rect.right = t.rect.left
                    else:
                        self.rect.left = t.rect.right
                    self.velocity.x = 0
                elif axis == 'y':
                    if self.velocity.y > 0:
                        self.rect.bottom = t.rect.top
                        self.on_ground = True
                    else:
                        self.rect.top = t.rect.bottom
                    self.velocity.y = 0

    def draw(self, surf, camera_offset):
        if self.invincible > 0 and (self.invincible // 5) % 2 == 0:
            return
        surf.blit(self.image, self.rect.move(camera_offset))


class Camera:
    """Editor + playtest camera.
    (x, y) = world coordinates of the viewport top-left corner.
    zoom   = pixel scale.
    """
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.x = 0
        self.y = 0
        self.zoom = 1.0

    @property
    def view_w(self):
        return CANVAS_WIDTH / self.zoom

    @property
    def view_h(self):
        return CANVAS_HEIGHT / self.zoom

    def update(self, target):
        """Follow a sprite (playtest)."""
        self.x = max(0, min(self.width - self.view_w, target.rect.centerx - self.view_w / 2))
        self.y = max(0, min(self.height - self.view_h, target.rect.centery - self.view_h / 2))

    def move(self, dx, dy):
        """Pan by screen-space delta."""
        self.x = max(0, min(self.width - self.view_w, self.x - dx / self.zoom))
        self.y = max(0, min(self.height - self.view_h, self.y - dy / self.zoom))

    def zoom_at(self, screen_x, screen_y, new_zoom):
        wx = screen_x / self.zoom + self.x
        wy = screen_y / self.zoom + self.y
        self.zoom = max(ZOOM_MIN, min(ZOOM_MAX, new_zoom))
        self.x = max(0, min(self.width - self.view_w, wx - screen_x / self.zoom))
        self.y = max(0, min(self.height - self.view_h, wy - screen_y / self.zoom))

    def world_to_screen(self, wx, wy):
        return ((wx - self.x) * self.zoom, (wy - self.y) * self.zoom)

    def screen_to_world(self, sx, sy):
        return (sx / self.zoom + self.x, sy / self.zoom + self.y)


class Layer:
    def __init__(self, name="Default", visible=True, locked=False, hidden=0):
        self.name = name
        self.visible = visible
        self.locked = locked
        self.hidden = hidden
        self.tiles = pygame.sprite.Group()
        self.bgos = pygame.sprite.Group()
        self.npcs = pygame.sprite.Group()
        self.tile_map = {}

    def add_tile(self, tile):
        self.tiles.add(tile)
        self.tile_map[(tile.rect.x, tile.rect.y)] = tile

    def remove_tile(self, tile):
        self.tiles.remove(tile)
        self.tile_map.pop((tile.rect.x, tile.rect.y), None)


class Section:
    def __init__(self, width=100, height=30):
        self.width = width * GRID_SIZE
        self.height = height * GRID_SIZE
        self.size_left = 0
        self.size_top = 0
        self.layers = [Layer("Default"), Layer("Destroyed Blocks"), Layer("Spawned NPCs")]
        self.current_layer_idx = 0
        self.bg_color = (92, 148, 252)
        self.bg_type = 0
        self.music = 1
        self.music_file = ""
        self.events = []
        self.warps = []
        self.phys_env_zones = []
        self.background_image = None
        self.start_x = 100
        self.start_y = 500
        self.player_direction = 0
        self.player_effect = 0
        self.rewarp_x = -1
        self.rewarp_y = -1
        self.warp_entrance = 0
        self.warp_exit = 0
        self.locked = False
        self.z_layers = [
            {"name": "Background", "priority": 0},
            {"name": "Default", "priority": 100},
            {"name": "Foreground", "priority": 200},
        ]

    def current_layer(self):
        return self.layers[self.current_layer_idx]

    def layer_by_name(self, name):
        for l in self.layers:
            if l.name == name:
                return l
        return self.layers[0]

    def get_solid_tiles(self):
        return [t for layer in self.layers if layer.visible for t in layer.tiles if t.is_solid]


class Level:
    def __init__(self):
        self.sections = [Section()]
        self.current_section_idx = 0
        self.name = "Untitled"
        self.author = "Unknown"
        self.description = ""
        self.license = ""
        self.website = ""
        self.version = "1.0"
        self.no_background = False
        self.time_limit = 400
        self.level_id = 0
        self.stars = 0
        self.initial_lives = 3
        self.initial_coins = 0
        self.max_coins = 0
        self.max_stars_total = 0
        self.max_stars_world = 0
        self.max_stars_level = 0
        self.no_credit = False
        self.restart_level = False
        self.system_id = 0
        self.hub_world_x = 0
        self.hub_world_y = 0
        self.hub_world_level = ""
        self.hub_world_episode = ""
        self.character_starts = [CharacterStart(i) for i in range(5)]
        self.stars_list = []
        self.generator_must_haves = []
        self.physics = {}
        self.luna_config = {}

    def current_section(self):
        return self.sections[self.current_section_idx]

    def current_layer(self):
        return self.current_section().current_layer()

    def collect_all_layer_names(self):
        names = set()
        for sec in self.sections:
            for layer in sec.layers:
                names.add(layer.name)
        return sorted(names)


# -------------------------
# FILE I/O (SMBX .lvl, .38a, .lvlx)
# -------------------------
# On-disk layouts follow the Moondust (PGE) File Library field for field:
#   .lvl   SMBX 1.0-1.3 text level ("SMBX64"), written as format 64 (SMBX 1.3)
#   .lvl   SMBX-38A text level when the file starts with "SMBXFile"
#   .38a   SMBX-38A text level ("SMBXFile66")
#   .lvlx  Moondust PGE-X text level
# Every reader parses into one neutral dict (absolute SMBX coordinates, PGE
# field names); _smbx_level_from_data / _smbx_data_from_level bridge it to the
# editor's per-section model. Files written by earlier MFB builds (binary
# "LVL\x1a", zipped .38a, XML .lvlx) still load through the legacy readers.

SMBX64_FORMAT_VERSION = 64
SMBX38A_FORMAT_VERSION = 66
SMBX_SECTION_COUNT = 21
SMBX_SECTION_ORIGIN_X = -200000
SMBX_SECTION_STRIDE = 20000
SMBX_SECTION_BOTTOM = -200000
SMBX_DEFAULT_BGCOLOR = 16291944
SMBX_STAR_NPC_IDS = (97, 196)
SMBX_CTRL_KEYS = ("altjump", "altrun", "down", "drop", "jump", "left",
                  "right", "run", "start", "up", "enable", "lock_keyboard")
# SMBX 1.0/1.1 "NPC inside block" codes -> SMBX64 codes
SMBX64_LEGACY_BLOCK_NPC = {100: 1009, 101: 1001, 102: 1014, 103: 1034,
                           104: 1035, 105: 1095, 201: 1186}
# editor warp direction (0=Up,1=Dn,2=L,3=R) <-> PGE entrance / exit enums
SMBX_ENTRANCE_FROM_EDITOR = {0: 1, 1: 3, 2: 2, 3: 4}
SMBX_EXIT_FROM_EDITOR = {0: 3, 1: 1, 2: 4, 3: 2}
SMBX_ENTRANCE_TO_EDITOR = {v: k for k, v in SMBX_ENTRANCE_FROM_EDITOR.items()}
SMBX_EXIT_TO_EDITOR = {v: k for k, v in SMBX_EXIT_FROM_EDITOR.items()}
# SMBX-38A container codes (N line, field b4) and NPC generator tables
SMBX38A_CONTAINER_TO_NPC = (0, 91, 96, 283, 284, 300, 347)
SMBX38A_CONTAINER_FROM_NPC = {91: 1, 96: 2, 283: 3, 284: 4, 300: 5, 347: 6}
SMBX38A_GEN_TYPES = (0, 2, 2, 2, 2, 1, 1, 1, 1, 0, 0, 0, 0, 3, 3, 3, 3,
                     4, 4, 4, 4, 3, 3, 3, 3, 4, 4, 4, 4)
SMBX38A_GEN_DIRS = (0, 1, 2, 3, 4, 1, 2, 3, 4, 9, 10, 11, 12, 1, 2, 3, 4,
                    1, 2, 3, 4, 9, 10, 11, 12, 9, 10, 11, 12)


# ---- number / text helpers ----
def _smbx_round(v):
    return int(math.floor(v + 0.5)) if v >= 0 else -int(math.floor(-v + 0.5))


def _smbx_int(s):
    s = str(s).strip()
    try:
        return int(s)
    except ValueError:
        return _smbx_round(float(s.replace(",", ".")))


def _smbx_float(s):
    return float(str(s).strip().replace(",", "."))


def _smbx_fmt_float(v):
    v = float(v)
    if v == int(v):
        return str(int(v))
    return "%.10g" % v


def _smbx_to_int(v, default=0):
    try:
        return _smbx_int(v)
    except (TypeError, ValueError):
        return default


def _smbx_vb_to_rgb(v):
    v = int(v) & 0xFFFFFF
    return (v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF)


def _smbx_rgb_to_vb(c):
    return (int(c[0]) & 0xFF) | ((int(c[1]) & 0xFF) << 8) | ((int(c[2]) & 0xFF) << 16)


def _smbx_read_text(filename):
    with open(filename, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    for enc in ("utf-8", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("latin-1")


def _smbx_write_text(filename, text, newline):
    with open(filename, "w", encoding="utf-8", newline=newline) as f:
        f.write(text)


# ---- neutral level data ----
def _smbx_new_data():
    return {"name": "", "stars": 0, "version": 0,
            "sections": [_smbx_new_section(i) for i in range(SMBX_SECTION_COUNT)],
            "players": [], "blocks": [], "bgos": [], "npcs": [], "doors": [],
            "physez": [], "layers": [], "events": [], "raw38a": []}


def _smbx_new_section(sid):
    return {"id": sid, "left": 0, "top": 0, "bottom": 0, "right": 0,
            "music_id": 0, "bgcolor": SMBX_DEFAULT_BGCOLOR, "wrap_h": False,
            "wrap_v": False, "offscreen": False, "background": 0,
            "lock_left": False, "lock_right": False, "lock_up": False,
            "lock_down": False, "underwater": False, "music_file": ""}


def _smbx_section_used(s):
    return not (s["left"] == 0 and s["top"] == 0 and s["bottom"] == 0 and s["right"] == 0)


def _smbx_new_player(pid):
    return {"id": pid, "x": 0, "y": 0, "w": 24, "h": 54 if pid == 1 else 60, "direction": 1}


def _smbx_new_block():
    return {"x": 0, "y": 0, "w": 32, "h": 32, "id": 1, "npc_id": 0,
            "invisible": False, "slippery": False, "layer": "Default",
            "event_destroy": "", "event_hit": "", "event_emptylayer": ""}


def _smbx_new_bgo():
    return {"x": 0, "y": 0, "id": 1, "layer": "Default",
            "z_offset": 0.0, "z_mode": 0, "smbx64_sp": -1}


def _smbx_new_npc():
    return {"x": 0, "y": 0, "direct": -1, "id": 1, "special_data": 0, "contents": 0,
            "generator": False, "generator_direct": 1, "generator_type": 1,
            "generator_period": 20, "msg": "", "friendly": False, "nomove": False,
            "is_boss": False, "layer": "Default", "event_activate": "",
            "event_die": "", "event_talk": "", "event_emptylayer": "",
            "attach_layer": ""}


def _smbx_new_door():
    return {"ix": 0, "iy": 0, "ox": 0, "oy": 0, "idirect": 1, "odirect": 1,
            "type": 0, "lname": "", "warpto": 0, "lvl_i": False, "lvl_o": False,
            "world_x": -1, "world_y": -1, "stars": 0, "layer": "Default",
            "unknown": False, "novehicles": False, "allownpc": False,
            "locked": False, "event_enter": "", "event_exit": ""}


def _smbx_new_phys():
    return {"x": 0, "y": 0, "w": 32, "h": 32, "buoy": 0.0, "env_type": 0,
            "layer": "Default"}


def _smbx_new_event_set(sid):
    return {"id": sid, "music_id": -1, "background_id": -1, "position_left": -1,
            "position_top": 0, "position_bottom": 0, "position_right": 0,
            "music_file": ""}


def _smbx_new_event(name=""):
    return {"name": name, "msg": "", "sound_id": 0, "end_game": 0,
            "layers_hide": [], "layers_show": [], "layers_toggle": [],
            "sets": [_smbx_new_event_set(i) for i in range(SMBX_SECTION_COUNT)],
            "trigger": "", "trigger_timer": 0, "nosmoke": False,
            "ctrls": dict.fromkeys(SMBX_CTRL_KEYS, False),
            "autostart": 0, "movelayer": "", "layer_speed_x": 0.0,
            "layer_speed_y": 0.0, "move_camera_x": 0.0, "move_camera_y": 0.0,
            "scroll_section": 0}


def _smbx_copy(d):
    out = {}
    for k, v in d.items():
        if isinstance(v, list):
            out[k] = [_smbx_copy(x) if isinstance(x, dict) else x for x in v]
        elif isinstance(v, dict):
            out[k] = _smbx_copy(v)
        else:
            out[k] = v
    return out


def _smbx_count_stars(data):
    return sum(1 for n in data["npcs"] if n["id"] in SMBX_STAR_NPC_IDS)


# ---- SMBX64 (.lvl, SMBX 1.0 ... 1.3) ----
class _SMBX64Reader:
    """Port of PGE TextInput::readCVSLine: values split on ',' or newline
    outside quotes, quotes dropped, CR ignored."""

    def __init__(self, text):
        self.text = text
        self.pos = 0
        self.n = len(text)

    def eof(self):
        return self.pos >= self.n

    def next(self):
        buf = []
        quote = False
        t = self.text
        i = self.pos
        while i < self.n:
            c = t[i]
            i += 1
            if c == '"':
                quote = not quote
                continue
            if not quote and (c == "\n" or c == ","):
                break
            if c != "\r":
                buf.append(c)
        self.pos = i
        return "".join(buf)


def _smbx64_bool(s):
    if s in ("#TRUE#", "true", "!0", "1"):
        return True
    if s in ("#FALSE#", "false", "0", ""):
        return False
    raise ValueError(f"Could not convert CSV bool: {s!r}")


def _smbx64_str(s):
    return s.replace('"', "'")


def _smbx64_parse(text):
    rd = _SMBX64Reader(text)
    data = _smbx_new_data()
    ver = _smbx_int(rd.next())
    data["version"] = ver
    if ver >= 17:
        data["stars"] = _smbx_int(rd.next())
    if ver >= 60:
        data["name"] = _smbx64_str(rd.next())

    sct = 21 if ver >= 8 else 6
    for i in range(sct):
        s = data["sections"][i]
        s["left"] = _smbx_int(rd.next())
        s["top"] = _smbx_int(rd.next())
        s["bottom"] = _smbx_int(rd.next())
        s["right"] = _smbx_int(rd.next())
        s["music_id"] = _smbx_int(rd.next())
        s["bgcolor"] = _smbx_int(rd.next())
        s["wrap_h"] = _smbx64_bool(rd.next())
        s["offscreen"] = _smbx64_bool(rd.next())
        s["background"] = _smbx_int(rd.next())
        if ver >= 1:
            s["lock_left"] = _smbx64_bool(rd.next())
        if ver >= 30:
            s["underwater"] = _smbx64_bool(rd.next())
        if ver >= 2:
            s["music_file"] = _smbx64_str(rd.next())

    for i in range(2):
        p = _smbx_new_player(i + 1)
        p["x"] = _smbx_int(rd.next())
        p["y"] = _smbx_int(rd.next())
        p["w"] = _smbx_int(rd.next())
        p["h"] = _smbx_int(rd.next())
        if p["x"] != 0 and p["y"] != 0 and p["w"] != 0 and p["h"] != 0:
            data["players"].append(p)

    # blocks
    line = rd.next()
    while line != "next":
        b = _smbx_new_block()
        b["x"] = _smbx_int(line)
        b["y"] = _smbx_int(rd.next())
        b["h"] = _smbx_int(rd.next())
        b["w"] = _smbx_int(rd.next())
        b["id"] = _smbx_int(rd.next())
        xnpc = _smbx_int(rd.next())
        xnpc = SMBX64_LEGACY_BLOCK_NPC.get(xnpc, xnpc)
        if xnpc != 0:
            xnpc = xnpc - 1000 if xnpc > 1000 else -xnpc
        b["npc_id"] = xnpc
        b["invisible"] = _smbx64_bool(rd.next())
        if ver >= 61:
            b["slippery"] = _smbx64_bool(rd.next())
        if ver >= 10:
            b["layer"] = _smbx64_str(rd.next())
        if ver >= 14:
            b["event_destroy"] = _smbx64_str(rd.next())
            b["event_hit"] = _smbx64_str(rd.next())
            b["event_emptylayer"] = _smbx64_str(rd.next())
        data["blocks"].append(b)
        line = rd.next()

    # BGOs
    line = rd.next()
    while line != "next":
        g = _smbx_new_bgo()
        g["x"] = _smbx_int(line)
        g["y"] = _smbx_int(rd.next())
        g["id"] = _smbx_int(rd.next())
        if ver >= 10:
            g["layer"] = _smbx64_str(rd.next())
        if ver < 30 and g["id"] == 65:      # SMBX 1.0 foreground BGO-65
            g["z_mode"] = 1
            g["smbx64_sp"] = 125
        data["bgos"].append(g)
        line = rd.next()

    # NPCs
    line = rd.next()
    while line != "next":
        n = _smbx_new_npc()
        n["x"] = _smbx_int(line)
        n["y"] = _smbx_int(rd.next())
        n["direct"] = _smbx_int(rd.next())
        n["id"] = nid = _smbx_int(rd.next())
        if nid in (76, 121, 122, 123, 124, 161, 176, 177, 243, 244,
                   28, 229, 230, 232, 233, 234, 236, 288, 289, 260):
            if nid == 76 and ver < 15:
                n["special_data"] = 0
            elif nid == 28 and ver < 31:
                n["special_data"] = 2
            else:
                n["special_data"] = _smbx_int(rd.next())
        elif nid in (91, 96, 283, 284):
            n["contents"] = _smbx_int(rd.next())
            if nid == 91 and n["contents"] == 288:
                n["special_data"] = _smbx_int(rd.next())
        if ver >= 3:
            n["generator"] = _smbx64_bool(rd.next())
            n["generator_direct"] = 1
            n["generator_type"] = 1
            if n["generator"]:
                n["generator_direct"] = _smbx_int(rd.next())
                if n["generator_direct"] < 0:
                    n["generator_direct"] = 1
                n["generator_type"] = _smbx_int(rd.next())
                n["generator_period"] = _smbx_int(rd.next())
        if ver >= 5:
            n["msg"] = _smbx64_str(rd.next())
        if ver >= 6:
            n["friendly"] = _smbx64_bool(rd.next())
            n["nomove"] = _smbx64_bool(rd.next())
        if ver >= 9:
            n["is_boss"] = _smbx64_bool(rd.next())
        elif nid in (15, 39, 86):
            n["is_boss"] = True
        if ver >= 10:
            n["layer"] = _smbx64_str(rd.next())
            n["event_activate"] = _smbx64_str(rd.next())
            n["event_die"] = _smbx64_str(rd.next())
            n["event_talk"] = _smbx64_str(rd.next())
        if ver >= 14:
            n["event_emptylayer"] = _smbx64_str(rd.next())
        if ver >= 63:
            n["attach_layer"] = _smbx64_str(rd.next())
        data["npcs"].append(n)
        line = rd.next()

    # warps
    line = rd.next()
    while (line != "next" and ver >= 10) or (ver < 10 and line != "" and not rd.eof()):
        d = _smbx_new_door()
        d["ix"] = _smbx_int(line)
        d["iy"] = _smbx_int(rd.next())
        d["ox"] = _smbx_int(rd.next())
        d["oy"] = _smbx_int(rd.next())
        d["idirect"] = _smbx_int(rd.next())
        d["odirect"] = _smbx_int(rd.next())
        d["type"] = _smbx_int(rd.next())
        if ver >= 3:
            d["lname"] = _smbx64_str(rd.next())
            d["warpto"] = _smbx_int(rd.next())
            d["lvl_i"] = _smbx64_bool(rd.next())
        if ver >= 4:
            d["lvl_o"] = _smbx64_bool(rd.next())
            d["world_x"] = _smbx_int(rd.next())
            d["world_y"] = _smbx_int(rd.next())
        if ver >= 7:
            d["stars"] = _smbx_int(rd.next())
        if ver >= 12:
            d["layer"] = _smbx64_str(rd.next())
            d["unknown"] = _smbx64_bool(rd.next())
        if ver >= 23:
            d["novehicles"] = _smbx64_bool(rd.next())
        if ver >= 25:
            d["allownpc"] = _smbx64_bool(rd.next())
        if ver >= 26:
            d["locked"] = _smbx64_bool(rd.next())
        data["doors"].append(d)
        line = rd.next()

    # water / quicksand
    if ver >= 29:
        line = rd.next()
        while line != "next":
            w = _smbx_new_phys()
            w["x"] = _smbx_int(line)
            w["y"] = _smbx_int(rd.next())
            w["w"] = _smbx_int(rd.next())
            w["h"] = _smbx_int(rd.next())
            w["buoy"] = _smbx_float(rd.next())
            if ver >= 62:
                w["env_type"] = 1 if _smbx64_bool(rd.next()) else 0
            w["layer"] = _smbx64_str(rd.next())
            data["physez"].append(w)
            line = rd.next()

    if ver >= 10:
        # layers
        line = rd.next()
        while line != "next" and not rd.eof() and line != "":
            data["layers"].append({"name": _smbx64_str(line),
                                   "hidden": _smbx64_bool(rd.next()),
                                   "locked": False})
            line = rd.next()

        # events
        line = rd.next()
        while line != "" and not rd.eof():
            e = _smbx_new_event(_smbx64_str(line))
            if ver >= 11:
                e["msg"] = _smbx64_str(rd.next())
            if ver >= 14:
                e["sound_id"] = _smbx_int(rd.next())
            if ver >= 18:
                e["end_game"] = _smbx_int(rd.next())
            for _ in range(sct):
                hide = _smbx64_str(rd.next())
                show = _smbx64_str(rd.next())
                toggle = _smbx64_str(rd.next()) if ver >= 14 else ""
                if hide:
                    e["layers_hide"].append(hide)
                if show:
                    e["layers_show"].append(show)
                if toggle:
                    e["layers_toggle"].append(toggle)
            if ver >= 13:
                for i in range(21):
                    st = e["sets"][i]
                    st["music_id"] = _smbx_int(rd.next())
                    st["background_id"] = _smbx_int(rd.next())
                    st["position_left"] = _smbx_int(rd.next())
                    st["position_top"] = _smbx_int(rd.next())
                    st["position_bottom"] = _smbx_int(rd.next())
                    st["position_right"] = _smbx_int(rd.next())
            if ver >= 26:
                e["trigger"] = _smbx64_str(rd.next())
                e["trigger_timer"] = _smbx_int(rd.next())
            if ver >= 27:
                e["nosmoke"] = _smbx64_bool(rd.next())
            if ver >= 28:
                for key in SMBX_CTRL_KEYS[:10]:
                    e["ctrls"][key] = _smbx64_bool(rd.next())
                pressed = any(e["ctrls"][k] for k in SMBX_CTRL_KEYS[:10])
                e["ctrls"]["enable"] = pressed
                e["ctrls"]["lock_keyboard"] = pressed
            if ver >= 32:
                e["autostart"] = 1 if _smbx64_bool(rd.next()) else 0
                e["movelayer"] = _smbx64_str(rd.next())
                e["layer_speed_x"] = _smbx_float(rd.next())
                e["layer_speed_y"] = _smbx_float(rd.next())
            if ver >= 33:
                e["move_camera_x"] = _smbx_float(rd.next())
                e["move_camera_y"] = _smbx_float(rd.next())
                e["scroll_section"] = _smbx_int(rd.next())
            data["events"].append(e)
            line = rd.next()
    return data


def _smbx64_w_int(v):
    return str(int(v)) + "\n"


def _smbx64_w_bool(v):
    return ("#TRUE#" if v else "#FALSE#") + "\n"


def _smbx64_w_str(s):
    s = str(s)
    for ch in ("\n", "\r", "\t", '"'):
        s = s.replace(ch, "")
    return '"' + s + '"\n'


def _smbx64_w_str_ml(s):
    s = str(s).replace("\t", "").replace('"', "'")
    return '"' + s + '"\n'


def _smbx64_w_float(v):
    return _smbx_fmt_float(v) + "\n"


def _smbx64_build(data):
    I, B, S, SM, F = (_smbx64_w_int, _smbx64_w_bool, _smbx64_w_str,
                      _smbx64_w_str_ml, _smbx64_w_float)
    out = []
    w = out.append
    w(I(SMBX64_FORMAT_VERSION))
    w(I(_smbx_count_stars(data)))
    w(S(data["name"]))

    for s in data["sections"][:SMBX_SECTION_COUNT]:
        w(I(s["left"])); w(I(s["top"])); w(I(s["bottom"])); w(I(s["right"]))
        w(I(s["music_id"])); w(I(s["bgcolor"]))
        w(B(s["wrap_h"])); w(B(s["offscreen"])); w(I(s["background"]))
        w(B(s["lock_left"])); w(B(s["underwater"])); w(S(s["music_file"]))
    for _ in range(len(data["sections"]), SMBX_SECTION_COUNT):
        w("0\n0\n0\n0\n0\n16291944\n#FALSE#\n#FALSE#\n0\n#FALSE#\n#FALSE#\n\"\"\n")

    for pid in (1, 2):
        p = next((p for p in data["players"] if p["id"] == pid), None)
        if p is None:
            w("0\n0\n0\n0\n")
        else:
            w(I(p["x"])); w(I(p["y"])); w(I(p["w"])); w(I(p["h"]))

    for b in sorted(data["blocks"], key=lambda b: (b["x"], b["y"])):
        w(I(b["x"])); w(I(b["y"])); w(I(b["h"])); w(I(b["w"])); w(I(b["id"]))
        npc = b["npc_id"]
        if npc < 0:
            npc = min(-npc, 99)
        elif npc != 0:
            npc += 1000
        w(I(npc)); w(B(b["invisible"])); w(B(b["slippery"])); w(S(b["layer"]))
        w(S(b["event_destroy"])); w(S(b["event_hit"])); w(S(b["event_emptylayer"]))
    w('"next"\n')

    for g in data["bgos"]:
        w(I(g["x"])); w(I(g["y"])); w(I(g["id"])); w(S(g["layer"]))
    w('"next"\n')

    for n in data["npcs"]:
        nid = n["id"]
        w(I(n["x"])); w(I(n["y"])); w(I(n["direct"])); w(I(nid))
        if nid in (76, 121, 122, 123, 124, 161, 176, 177, 243, 244,
                   28, 229, 230, 232, 233, 234, 236, 288, 289, 260):
            w(I(n["special_data"]))
        elif nid in (283, 91, 284, 96):
            w(I(n["contents"]))
            if nid == 91 and n["contents"] == 288:
                w(I(n["special_data"]))
        w(B(n["generator"]))
        if n["generator"]:
            w(I(n["generator_direct"])); w(I(n["generator_type"]))
            w(I(n["generator_period"]))
        w(SM(n["msg"]))
        w(B(n["friendly"])); w(B(n["nomove"])); w(B(n["is_boss"]))
        w(S(n["layer"])); w(S(n["event_activate"])); w(S(n["event_die"]))
        w(S(n["event_talk"])); w(S(n["event_emptylayer"])); w(S(n["attach_layer"]))
    w('"next"\n')

    for d in data["doors"]:
        w(I(d["ix"])); w(I(d["iy"])); w(I(d["ox"])); w(I(d["oy"]))
        w(I(d["idirect"])); w(I(d["odirect"])); w(I(d["type"]))
        w(S(d["lname"])); w(I(d["warpto"])); w(B(d["lvl_i"]))
        w(B(d["lvl_o"])); w(I(d["world_x"])); w(I(d["world_y"]))
        w(I(d["stars"])); w(S(d["layer"])); w(B(d["unknown"]))
        w(B(d["novehicles"])); w(B(d["allownpc"])); w(B(d["locked"]))
    w('"next"\n')

    for p in data["physez"]:
        w(I(p["x"])); w(I(p["y"])); w(I(p["w"])); w(I(p["h"]))
        w(I(_smbx_round(p["buoy"]))); w(B(p["env_type"] != 0)); w(S(p["layer"]))
    w('"next"\n')

    for l in data["layers"]:
        w(S(l["name"])); w(B(l["hidden"]))
    w('"next"\n')

    for e in data["events"]:
        w(S(e["name"])); w(SM(e["msg"])); w(I(e["sound_id"])); w(I(e["end_game"]))
        for j in range(20):
            w(S(e["layers_hide"][j] if j < len(e["layers_hide"]) else ""))
            w(S(e["layers_show"][j] if j < len(e["layers_show"]) else ""))
            w(S(e["layers_toggle"][j] if j < len(e["layers_toggle"]) else ""))
        w('""\n""\n""\n')          # 21st entry: SMBX 1.3 bug protector
        sets = e["sets"][:SMBX_SECTION_COUNT]
        for st in sets:
            w(I(st["music_id"])); w(I(st["background_id"]))
            w(I(st["position_left"])); w(I(st["position_top"]))
            w(I(st["position_bottom"])); w(I(st["position_right"]))
        for _ in range(len(sets), SMBX_SECTION_COUNT):
            w("-1\n-1\n-1\n0\n0\n0\n")
        w(S(e["trigger"])); w(I(e["trigger_timer"])); w(B(e["nosmoke"]))
        for key in SMBX_CTRL_KEYS[:10]:
            w(B(e["ctrls"][key]))
        w(B(e["autostart"] > 0)); w(S(e["movelayer"]))
        w(F(e["layer_speed_x"])); w(F(e["layer_speed_y"]))
        w(F(e["move_camera_x"])); w(F(e["move_camera_y"])); w(I(e["scroll_section"]))
    return "".join(out)


# ---- PGE-X (.lvlx) ----
_PGEX_ESC = {"\n": "\\n", "\r": "\\r", '"': '\\"', ";": "\\;", ":": "\\:",
             "[": "\\[", "]": "\\]", ",": "\\,", "%": "\\%", "\\": "\\\\"}
_PGEX_UNESC = {"n": "\n", "r": "\r"}


def _pgex_w_str(s):
    return '"' + "".join(_PGEX_ESC.get(c, c) for c in str(s)) + '"'


def _pgex_w_strarr(items):
    return "[" + ",".join(_pgex_w_str(x) for x in items) + "]"


def _pgex_value(key, raw):
    if raw == "":
        return ""
    return f"{key}:{raw};"


def _pgex_unescape(s):
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n:
            out.append(_PGEX_UNESC.get(s[i + 1], s[i + 1]))
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _pgex_split(s, sep):
    """Split on `sep` that is neither escaped nor inside a quoted string."""
    parts, buf = [], []
    quote = False
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n:
            buf.append(s[i:i + 2])
            i += 2
            continue
        if c == '"':
            quote = not quote
        if c == sep and not quote:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(c)
        i += 1
    parts.append("".join(buf))
    return parts


def _pgex_fields(line):
    fields = {}
    for part in _pgex_split(line, ";"):
        if not part.strip():
            continue
        kv = _pgex_split(part, ":")
        key = kv[0].strip()
        fields[key] = ":".join(kv[1:])
    return fields


def _pgex_str(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"' and not raw.endswith('\\"') or raw == '""':
        raw = raw[1:-1]
    elif raw.startswith('"'):
        raw = raw[1:]
    return _pgex_unescape(raw)


def _pgex_strarr(raw):
    raw = raw.strip()
    if raw.startswith("["):
        raw = raw[1:]
    if raw.endswith("]") and not raw.endswith("\\]"):
        raw = raw[:-1]
    if not raw:
        return []
    return [_pgex_str(x) for x in _pgex_split(raw, ",")]


def _pgex_get(f, key, kind, default):
    if key not in f:
        return default
    raw = f[key]
    try:
        if kind == "s":
            return _pgex_str(raw)
        if kind == "i":
            return _smbx_int(raw)
        if kind == "f":
            return _smbx_float(raw)
        if kind == "b":
            return raw.strip() not in ("", "0")
        if kind == "a":
            return _pgex_strarr(raw)
    except ValueError:
        return default
    return default


def _pgex_parse_sections(text):
    blocks = {}
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if current is None:
            current = line
            blocks.setdefault(current, [])
            continue
        if line == current + "_END":
            current = None
            continue
        blocks[current].append(_pgex_fields(line))
    return blocks


def _lvlx_parse(text):
    data = _smbx_new_data()
    data["version"] = 67
    secs = _pgex_parse_sections(text)
    g = _pgex_get
    for f in secs.get("HEAD", []):
        data["name"] = g(f, "TL", "s", data["name"])
        data["stars"] = g(f, "SZ", "i", data["stars"])
    for f in secs.get("SECTION", []):
        sid = g(f, "SC", "i", 0)
        if not 0 <= sid < SMBX_SECTION_COUNT:
            continue
        s = data["sections"][sid]
        s["left"] = g(f, "L", "i", 0)
        s["right"] = g(f, "R", "i", 0)
        s["top"] = g(f, "T", "i", 0)
        s["bottom"] = g(f, "B", "i", 0)
        s["music_id"] = g(f, "MZ", "i", 0)
        s["music_file"] = g(f, "MF", "s", "")
        s["background"] = g(f, "BG", "i", 0)
        s["wrap_h"] = g(f, "CS", "b", False)
        s["wrap_v"] = g(f, "CSV", "b", False)
        s["offscreen"] = g(f, "OE", "b", False)
        s["lock_left"] = g(f, "SR", "b", False)
        s["lock_right"] = g(f, "SL", "b", False)
        s["lock_up"] = g(f, "SD", "b", False)
        s["lock_down"] = g(f, "SU", "b", False)
        s["underwater"] = g(f, "UW", "b", False)
    for f in secs.get("STARTPOINT", []):
        p = _smbx_new_player(g(f, "ID", "i", 1))
        p["x"] = g(f, "X", "i", 0)
        p["y"] = g(f, "Y", "i", 0)
        p["direction"] = g(f, "D", "i", 1)
        data["players"].append(p)
    for f in secs.get("BLOCK", []):
        b = _smbx_new_block()
        b["id"] = g(f, "ID", "i", 1)
        b["x"] = g(f, "X", "i", 0)
        b["y"] = g(f, "Y", "i", 0)
        b["w"] = g(f, "W", "i", 32)
        b["h"] = g(f, "H", "i", 32)
        b["npc_id"] = g(f, "CN", "i", 0)
        b["invisible"] = g(f, "IV", "b", False)
        b["slippery"] = g(f, "SL", "b", False)
        b["layer"] = g(f, "LR", "s", "Default")
        b["event_destroy"] = g(f, "ED", "s", "")
        b["event_hit"] = g(f, "EH", "s", "")
        b["event_emptylayer"] = g(f, "EE", "s", "")
        data["blocks"].append(b)
    for f in secs.get("BGO", []):
        o = _smbx_new_bgo()
        o["id"] = g(f, "ID", "i", 1)
        o["x"] = g(f, "X", "i", 0)
        o["y"] = g(f, "Y", "i", 0)
        o["z_offset"] = g(f, "ZO", "f", 0.0)
        o["z_mode"] = g(f, "ZP", "i", 0)
        o["smbx64_sp"] = g(f, "SP", "i", -1)
        o["layer"] = g(f, "LR", "s", "Default")
        data["bgos"].append(o)
    for f in secs.get("NPC", []):
        n = _smbx_new_npc()
        n["id"] = g(f, "ID", "i", 1)
        n["x"] = g(f, "X", "i", 0)
        n["y"] = g(f, "Y", "i", 0)
        n["direct"] = g(f, "D", "i", -1)
        n["contents"] = g(f, "CN", "i", 0)
        n["special_data"] = g(f, "S1", "i", 0)
        n["generator"] = g(f, "GE", "b", False)
        n["generator_type"] = g(f, "GT", "i", 1)
        n["generator_direct"] = g(f, "GD", "i", 1)
        n["generator_period"] = g(f, "GM", "i", 20)
        n["msg"] = g(f, "MG", "s", "")
        n["friendly"] = g(f, "FD", "b", False)
        n["nomove"] = g(f, "NM", "b", False)
        n["is_boss"] = g(f, "BS", "b", False)
        n["layer"] = g(f, "LR", "s", "Default")
        n["attach_layer"] = g(f, "LA", "s", "")
        n["event_activate"] = g(f, "EA", "s", "")
        n["event_die"] = g(f, "ED", "s", "")
        n["event_talk"] = g(f, "ET", "s", "")
        n["event_emptylayer"] = g(f, "EE", "s", "")
        data["npcs"].append(n)
    for f in secs.get("PHYSICS", []):
        p = _smbx_new_phys()
        p["env_type"] = g(f, "ET", "i", 0)
        p["x"] = g(f, "X", "i", 0)
        p["y"] = g(f, "Y", "i", 0)
        p["w"] = g(f, "W", "i", 32)
        p["h"] = g(f, "H", "i", 32)
        p["layer"] = g(f, "LR", "s", "Default")
        data["physez"].append(p)
    for f in secs.get("DOORS", []):
        d = _smbx_new_door()
        d["ix"] = g(f, "IX", "i", 0)
        d["iy"] = g(f, "IY", "i", 0)
        d["ox"] = g(f, "OX", "i", 0)
        d["oy"] = g(f, "OY", "i", 0)
        d["type"] = g(f, "DT", "i", 0)
        d["idirect"] = g(f, "ID", "i", 1)
        d["odirect"] = g(f, "OD", "i", 1)
        d["world_x"] = g(f, "WX", "i", -1)
        d["world_y"] = g(f, "WY", "i", -1)
        d["lname"] = g(f, "LF", "s", "")
        d["warpto"] = g(f, "LI", "i", 0)
        d["lvl_i"] = g(f, "ET", "b", False)
        d["lvl_o"] = g(f, "EX", "b", False)
        d["stars"] = g(f, "SL", "i", 0)
        d["novehicles"] = g(f, "NV", "b", False)
        d["allownpc"] = g(f, "AI", "b", False)
        d["locked"] = g(f, "LC", "b", False)
        d["layer"] = g(f, "LR", "s", "Default")
        d["event_enter"] = g(f, "EE", "s", "")
        d["event_exit"] = g(f, "EEX", "s", "")
        data["doors"].append(d)
    for f in secs.get("LAYERS", []):
        data["layers"].append({"name": g(f, "LR", "s", "Default"),
                               "hidden": g(f, "HD", "b", False),
                               "locked": g(f, "LC", "b", False)})
    pc_order = ("up", "down", "left", "right", "run", "jump", "drop", "start",
                "altrun", "altjump", "enable", "lock_keyboard")
    for f in secs.get("EVENTS_CLASSIC", []):
        e = _smbx_new_event(g(f, "ET", "s", ""))
        e["msg"] = g(f, "MG", "s", "")
        e["sound_id"] = g(f, "SD", "i", 0)
        e["end_game"] = g(f, "EG", "i", 0)
        e["layers_hide"] = g(f, "LH", "a", [])
        e["layers_show"] = g(f, "LS", "a", [])
        e["layers_toggle"] = g(f, "LT", "a", [])
        for item in g(f, "SSS", "a", []):
            sf = _pgex_fields(item)
            sid = g(sf, "ID", "i", -1)
            if not 0 <= sid < SMBX_SECTION_COUNT:
                continue
            st = e["sets"][sid]
            st["position_left"] = g(sf, "SL", "i", -1)
            st["position_top"] = g(sf, "ST", "i", 0)
            st["position_bottom"] = g(sf, "SB", "i", 0)
            st["position_right"] = g(sf, "SR", "i", 0)
            st["music_id"] = g(sf, "MI", "i", -1)
            st["music_file"] = g(sf, "MF", "s", "")
            st["background_id"] = g(sf, "BG", "i", -1)
        e["trigger"] = g(f, "TE", "s", "")
        e["trigger_timer"] = g(f, "TD", "i", 0)
        e["nosmoke"] = g(f, "DS", "b", False)
        e["autostart"] = g(f, "AU", "i", 0)
        pc = f.get("PC", "").strip()
        for i, key in enumerate(pc_order):
            if i < len(pc):
                e["ctrls"][key] = pc[i] == "1"
        e["movelayer"] = g(f, "ML", "s", "")
        e["layer_speed_x"] = g(f, "MX", "f", 0.0)
        e["layer_speed_y"] = g(f, "MY", "f", 0.0)
        e["scroll_section"] = g(f, "AS", "i", 0)
        e["move_camera_x"] = g(f, "AX", "f", 0.0)
        e["move_camera_y"] = g(f, "AY", "f", 0.0)
        data["events"].append(e)
    return data


def _lvlx_build(data):
    V, S, A = _pgex_value, _pgex_w_str, _pgex_w_strarr
    I = lambda v: str(int(v))
    Bo = lambda v: "1" if v else "0"
    Fl = _smbx_fmt_float
    out = []
    head = ""
    if data["name"]:
        head += V("TL", S(data["name"]))
    stars = _smbx_count_stars(data)
    if stars > 0:
        head += V("SZ", I(stars))
    if head:
        out.append("HEAD\n" + head + "\nHEAD_END\n")

    used = [s for s in data["sections"] if _smbx_section_used(s)]
    if used:
        out.append("SECTION\n")
        for s in used:
            line = (V("SC", I(s["id"])) + V("L", I(s["left"])) + V("R", I(s["right"])) +
                    V("T", I(s["top"])) + V("B", I(s["bottom"])) +
                    V("MZ", I(s["music_id"])) + V("MF", S(s["music_file"])) +
                    V("BG", I(s["background"])))
            for key, flag in (("CS", "wrap_h"), ("CSV", "wrap_v"), ("OE", "offscreen"),
                              ("SR", "lock_left"), ("SL", "lock_right"),
                              ("SD", "lock_up"), ("SU", "lock_down"),
                              ("UW", "underwater")):
                if s[flag]:
                    line += V(key, "1")
            out.append(line + "\n")
        out.append("SECTION_END\n")

    if data["players"]:
        out.append("STARTPOINT\n")
        for p in data["players"]:
            out.append(V("ID", I(p["id"])) + V("X", I(p["x"])) + V("Y", I(p["y"])) +
                       V("D", I(p.get("direction", 1))) + "\n")
        out.append("STARTPOINT_END\n")

    if data["blocks"]:
        out.append("BLOCK\n")
        for b in data["blocks"]:
            line = (V("ID", I(b["id"])) + V("X", I(b["x"])) + V("Y", I(b["y"])) +
                    V("W", I(b["w"])) + V("H", I(b["h"])))
            if b["npc_id"] != 0:
                line += V("CN", I(b["npc_id"]))
            if b["invisible"]:
                line += V("IV", "1")
            if b["slippery"]:
                line += V("SL", "1")
            if b["layer"] != "Default":
                line += V("LR", S(b["layer"]))
            for key, ev in (("ED", "event_destroy"), ("EH", "event_hit"),
                            ("EE", "event_emptylayer")):
                if b[ev]:
                    line += V(key, S(b[ev]))
            out.append(line + "\n")
        out.append("BLOCK_END\n")

    if data["bgos"]:
        out.append("BGO\n")
        for o in data["bgos"]:
            line = V("ID", I(o["id"])) + V("X", I(o["x"])) + V("Y", I(o["y"]))
            if abs(o["z_offset"]) > 1e-12:
                line += V("ZO", Fl(o["z_offset"]))
            if o["z_mode"] != 0:
                line += V("ZP", I(o["z_mode"]))
            if o["smbx64_sp"] != -1:
                line += V("SP", I(o["smbx64_sp"]))
            if o["layer"] != "Default":
                line += V("LR", S(o["layer"]))
            out.append(line + "\n")
        out.append("BGO_END\n")

    if data["npcs"]:
        out.append("NPC\n")
        for n in data["npcs"]:
            line = (V("ID", I(n["id"])) + V("X", I(n["x"])) + V("Y", I(n["y"])) +
                    V("D", I(n["direct"])))
            if n["contents"] != 0:
                line += V("CN", I(n["contents"]))
            if n["special_data"] != 0:
                line += V("S1", I(n["special_data"]))
            if n["generator"]:
                line += (V("GE", "1") + V("GT", I(n["generator_type"])) +
                         V("GD", I(n["generator_direct"])) +
                         V("GM", I(n["generator_period"])))
            if n["msg"]:
                line += V("MG", S(n["msg"]))
            if n["friendly"]:
                line += V("FD", "1")
            if n["nomove"]:
                line += V("NM", "1")
            if n["is_boss"]:
                line += V("BS", "1")
            if n["layer"] != "Default":
                line += V("LR", S(n["layer"]))
            if n["attach_layer"]:
                line += V("LA", S(n["attach_layer"]))
            for key, ev in (("EA", "event_activate"), ("ED", "event_die"),
                            ("ET", "event_talk"), ("EE", "event_emptylayer")):
                if n[ev]:
                    line += V(key, S(n[ev]))
            out.append(line + "\n")
        out.append("NPC_END\n")

    if data["physez"]:
        out.append("PHYSICS\n")
        for p in data["physez"]:
            line = (V("ET", I(p["env_type"])) + V("X", I(p["x"])) + V("Y", I(p["y"])) +
                    V("W", I(p["w"])) + V("H", I(p["h"])))
            if p["layer"] != "Default":
                line += V("LR", S(p["layer"]))
            out.append(line + "\n")
        out.append("PHYSICS_END\n")

    if data["doors"]:
        out.append("DOORS\n")
        for d in data["doors"]:
            line = (V("IX", I(d["ix"])) + V("IY", I(d["iy"])) +
                    V("OX", I(d["ox"])) + V("OY", I(d["oy"])) +
                    V("DT", I(d["type"])) + V("ID", I(d["idirect"])) +
                    V("OD", I(d["odirect"])))
            if d["world_x"] != -1 and d["world_y"] != -1:
                line += V("WX", I(d["world_x"])) + V("WY", I(d["world_y"]))
            if d["lname"]:
                line += V("LF", S(d["lname"])) + V("LI", I(d["warpto"]))
            if d["lvl_i"]:
                line += V("ET", "1")
            if d["lvl_o"]:
                line += V("EX", "1")
            if d["stars"] > 0:
                line += V("SL", I(d["stars"]))
            if d["novehicles"]:
                line += V("NV", "1")
            if d["allownpc"]:
                line += V("AI", "1")
            if d["locked"]:
                line += V("LC", "1")
            if d["layer"] != "Default":
                line += V("LR", S(d["layer"]))
            if d["event_enter"]:
                line += V("EE", S(d["event_enter"]))
            if d["event_exit"]:
                line += V("EEX", S(d["event_exit"]))
            out.append(line + "\n")
        out.append("DOORS_END\n")

    if data["layers"]:
        out.append("LAYERS\n")
        for l in data["layers"]:
            line = V("LR", S(l["name"]))
            if l["hidden"]:
                line += V("HD", "1")
            if l.get("locked"):
                line += V("LC", "1")
            out.append(line + "\n")
        out.append("LAYERS_END\n")

    if data["events"]:
        out.append("EVENTS_CLASSIC\n")
        pc_order = ("up", "down", "left", "right", "run", "jump", "drop", "start",
                    "altrun", "altjump", "enable", "lock_keyboard")
        for e in data["events"]:
            line = V("ET", S(e["name"]))
            if e["msg"]:
                line += V("MG", S(e["msg"]))
            if e["sound_id"] != 0:
                line += V("SD", I(e["sound_id"]))
            if e["end_game"] != 0:
                line += V("EG", I(e["end_game"]))
            if e["layers_hide"]:
                line += V("LH", A(e["layers_hide"]))
            if e["layers_show"]:
                line += V("LS", A(e["layers_show"]))
            if e["layers_toggle"]:
                line += V("LT", A(e["layers_toggle"]))
            sets = []
            for st in e["sets"]:
                entry = V("ID", I(st["id"]))
                has = False
                custom = st["position_left"] not in (-1, -2)
                if st["position_left"] != -1:
                    entry += V("SL", I(st["position_left"])); has = True
                for key, k in (("ST", "position_top"), ("SB", "position_bottom"),
                               ("SR", "position_right")):
                    if custom and st[k] != 0:
                        entry += V(key, I(st[k])); has = True
                if st["music_id"] != -1:
                    entry += V("MI", I(st["music_id"])); has = True
                if st["music_file"]:
                    entry += V("MF", S(st["music_file"])); has = True
                if st["background_id"] != -1:
                    entry += V("BG", I(st["background_id"])); has = True
                if has:
                    sets.append(entry)
            if sets:
                line += V("SSS", A(sets))
            if e["trigger"]:
                line += V("TE", S(e["trigger"]))
                if e["trigger_timer"] > 0:
                    line += V("TD", I(e["trigger_timer"]))
            if e["nosmoke"]:
                line += V("DS", "1")
            if e["autostart"] > 0:
                line += V("AU", I(e["autostart"]))
            ctrls = [e["ctrls"][k] for k in pc_order]
            if any(ctrls):
                line += V("PC", "".join("1" if c else "0" for c in ctrls))
            if e["movelayer"]:
                line += (V("ML", S(e["movelayer"])) + V("MX", Fl(e["layer_speed_x"])) +
                         V("MY", Fl(e["layer_speed_y"])))
            line += (V("AS", I(e["scroll_section"])) + V("AX", Fl(e["move_camera_x"])) +
                     V("AY", Fl(e["move_camera_y"])))
            out.append(line + "\n")
        out.append("EVENTS_CLASSIC_END\n")
    return "".join(out)


# ---- SMBX-38A (.38a / .lvl "SMBXFile") ----
def _s38_enc(s):
    return "".join("%%%02X" % b for b in str(s).encode("utf-8"))


def _s38_dec(s):
    return urllib.parse.unquote(s, encoding="utf-8", errors="replace")


def _s38_layer(s):
    s = _s38_dec(s)
    return s if s else "Default"


def _s38_layer_out(name):
    return "" if name == "Default" else _s38_enc(name)


def _s38_bool(s):
    return s.strip() not in ("", "0")


def _s38_field(fields, i, default=""):
    return fields[i] if i < len(fields) else default


def _s38_sub(fields, i, sep=","):
    return _s38_field(fields, i).split(sep)


def _s38_bg_from(v):
    if v == 2:
        return 13
    if 3 <= v <= 13:
        return v - 1
    return v


def _s38_bg_to(v):
    if v == 13:
        return 2
    if 2 <= v <= 12:
        return v + 1
    return v


def _s38_gen_pge_type(t):
    return {0: 2, 1: 1, 4: 0}.get(t, t)


def _s38_gen_code(pge_type, direct):
    if direct == 0:
        return 0
    for code in range(1, len(SMBX38A_GEN_TYPES)):
        if (_s38_gen_pge_type(SMBX38A_GEN_TYPES[code]) == pge_type
                and SMBX38A_GEN_DIRS[code] == direct):
            return code
    return 0


def _s38_frames_from_ds(ds):
    return _smbx_round(ds * 6.5)


def _s38_ds_from_frames(fr):
    return _smbx_round(fr / 6.5)


def _smbx38a_parse(text):
    data = _smbx_new_data()
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines or not lines[0].startswith("SMBXFile"):
        raise ValueError("Not an SMBX-38A level file")
    data["version"] = _smbx_to_int(lines[0][8:], SMBX38A_FORMAT_VERSION)
    for line in lines[1:]:
        if not line:
            continue
        f = line.split("|")
        ident = f[0]
        if ident == "A":
            data["stars"] = _smbx_to_int(_s38_field(f, 1), 0)
            data["name"] = _s38_dec(_s38_field(f, 2))
            if len(f) > 3 and (f[3] or _s38_field(f, 4)):
                data["raw38a"].append(("A", line))
        elif ident in ("P1", "P2"):
            p = _smbx_new_player(1 if ident == "P1" else 2)
            p["x"] = _smbx_int(f[1])
            p["y"] = _smbx_int(f[2])
            data["players"].append(p)
        elif ident == "M":
            sid = max(0, _smbx_int(f[1]) - 1)
            if sid >= SMBX_SECTION_COUNT:
                continue
            s = data["sections"][sid]
            x, y, w, h = (_smbx_float(f[i]) for i in (2, 3, 4, 5))
            s["underwater"] = _s38_bool(f[6])
            s["wrap_h"] = _s38_bool(f[7])
            s["offscreen"] = _s38_bool(f[8])
            s["lock_left"] = f[9] == "1"
            s["lock_right"] = f[9] == "2"
            s["lock_up"] = f[10] == "1"
            s["lock_down"] = f[10] == "2"
            s["wrap_v"] = _s38_bool(f[11])
            s["music_id"] = _smbx_int(f[12])
            s["background"] = _s38_bg_from(_smbx_int(_s38_sub(f, 13)[0]))
            s["music_file"] = _s38_dec(_s38_field(f, 14))
            if x or y or w or h:
                s["left"] = _smbx_round(x)
                s["top"] = _smbx_round(y)
                s["right"] = _smbx_round(x + w)
                s["bottom"] = _smbx_round(y + h)
        elif ident == "B":
            b = _smbx_new_block()
            b["layer"] = _s38_layer(_s38_sub(f, 1)[0])
            b["id"] = _smbx_int(_s38_sub(f, 2)[0])
            b["x"] = _smbx_int(f[3])
            b["y"] = _smbx_int(f[4])
            cont = _s38_sub(f, 5)[0]
            if cont.strip():
                v = _smbx_int(cont)
                b["npc_id"] = -v if v < 1000 else v - 1000
            b["slippery"] = _s38_bool(_s38_sub(f, 6)[0])
            b["invisible"] = _s38_bool(_s38_field(f, 7))
            ev = _s38_sub(f, 8)
            b["event_destroy"] = _s38_dec(_s38_field(ev, 0))
            b["event_hit"] = _s38_dec(_s38_field(ev, 1))
            b["event_emptylayer"] = _s38_dec(_s38_field(ev, 2))
            b["w"] = abs(_smbx_int(_s38_field(f, 9, "32")))
            b["h"] = _smbx_int(_s38_field(f, 10, "32"))
            data["blocks"].append(b)
        elif ident == "T":
            o = _smbx_new_bgo()
            o["layer"] = _s38_layer(f[1])
            o["id"] = _smbx_int(_s38_sub(f, 2)[0])
            o["x"] = _smbx_int(f[3])
            o["y"] = _smbx_int(f[4])
            data["bgos"].append(o)
        elif ident == "N":
            n = _smbx_new_npc()
            n["layer"] = _s38_layer(_s38_sub(f, 1)[0])
            n["id"] = _smbx_int(_s38_sub(f, 2)[0])
            n["x"] = _smbx_int(f[3])
            n["y"] = _smbx_int(f[4])
            bsub = _s38_sub(f, 5)
            n["direct"] = {1: -1, 0: 1}.get(_smbx_to_int(_s38_field(bsub, 0), -1), 0)
            n["friendly"] = _s38_bool(_s38_field(bsub, 1))
            n["nomove"] = _s38_bool(_s38_field(bsub, 2))
            cont = _smbx_to_int(_s38_field(bsub, 3), 0)
            if cont > 0:
                n["contents"] = n["id"]
                if cont <= 6:
                    n["id"] = SMBX38A_CONTAINER_TO_NPC[cont]
                else:
                    n["contents"] = 0
            special = _smbx_round(_smbx_float(_s38_field(f, 6, "0") or "0"))
            if n["id"] in (15, 39, 86):
                n["is_boss"] = special != 0
                special = 0
            n["special_data"] = special
            ev = _s38_sub(f, 7)
            n["event_die"] = _s38_dec(_s38_field(ev, 0))
            n["event_talk"] = _s38_dec(_s38_field(ev, 1))
            n["event_activate"] = _s38_dec(_s38_field(ev, 2))
            n["event_emptylayer"] = _s38_dec(_s38_field(ev, 3))
            n["attach_layer"] = _s38_dec(_s38_field(_s38_sub(f, 8), 0))
            gen = _s38_sub(f, 9)
            n["generator"] = _s38_bool(_s38_field(gen, 0))
            period = _smbx_to_int(_s38_field(gen, 1, "65"), 65)
            code = _smbx_to_int(_s38_field(gen, 2, "0"), 0)
            if code == 0 or code >= len(SMBX38A_GEN_TYPES):
                n["generator_type"], n["generator_direct"] = 0, 0
            else:
                n["generator_type"] = _s38_gen_pge_type(SMBX38A_GEN_TYPES[code])
                n["generator_direct"] = SMBX38A_GEN_DIRS[code]
            n["generator_period"] = _s38_ds_from_frames(period)
            n["msg"] = _s38_dec(_s38_field(f, 10))
            data["npcs"].append(n)
        elif ident == "Q":
            p = _smbx_new_phys()
            p["layer"] = _s38_layer(f[1])
            p["x"] = _smbx_int(f[2])
            p["y"] = _smbx_int(f[3])
            p["w"] = _smbx_int(f[4])
            p["h"] = _smbx_int(f[5])
            p["env_type"] = _smbx_to_int(_s38_sub(f, 6)[0], 1) - 1
            data["physez"].append(p)
        elif ident == "W":
            d = _smbx_new_door()
            d["layer"] = _s38_layer(f[1])
            d["ix"] = _smbx_int(f[2])
            d["iy"] = _smbx_int(f[3])
            d["ox"] = _smbx_int(f[4])
            d["oy"] = _smbx_int(f[5])
            d["type"] = _smbx_int(f[6]) % 100
            d["idirect"] = _smbx_int(f[7])
            d["odirect"] = {1: 3, 2: 4, 3: 1, 4: 2}.get(_smbx_int(f[8]), _smbx_int(f[8]))
            d["stars"] = _smbx_to_int(_s38_sub(f, 9)[0], 0)
            flags = _s38_sub(f, 10)
            d["locked"] = _s38_bool(_s38_field(flags, 0))
            d["novehicles"] = _s38_bool(_s38_field(flags, 1))
            d["allownpc"] = _s38_bool(_s38_field(flags, 2))
            d["lname"] = _s38_dec(_s38_field(f, 11))
            d["warpto"] = _smbx_to_int(_s38_field(f, 12), 0)
            d["lvl_i"] = _s38_bool(_s38_field(f, 13))
            d["world_x"] = _smbx_to_int(_s38_field(f, 14), -1)
            d["world_y"] = _smbx_to_int(_s38_field(f, 15), -1)
            d["lvl_o"] = _s38_bool(_s38_field(f, 16))
            d["event_enter"] = _s38_dec(_s38_field(f, 17))
            if d["type"] == 2:
                d["idirect"], d["odirect"] = 1, 1
            data["doors"].append(d)
        elif ident == "L":
            data["layers"].append({"name": _s38_layer(f[1]),
                                   "hidden": not _s38_bool(_s38_field(f, 2, "1")),
                                   "locked": False})
        elif ident == "E":
            e = _smbx_new_event(_s38_dec(f[1]))
            e["msg"] = _s38_dec(_s38_field(f, 2))
            e["autostart"] = _smbx_to_int(_s38_sub(f, 3)[0], 0)
            el = _s38_field(f, 4).split("/")
            e["nosmoke"] = _s38_bool(_s38_field(el, 0))
            for idx, key in ((1, "layers_show"), (2, "layers_hide"), (3, "layers_toggle")):
                e[key] = [_s38_dec(x) for x in _s38_field(el, idx).split(",") if x]
            for mv in [m for m in _s38_field(f, 5).split("/") if m]:
                parts = mv.split(",")
                e["movelayer"] = _s38_dec(parts[0])
                try:
                    e["layer_speed_x"] = float(_s38_dec(_s38_field(parts, 1, "0")) or 0)
                    e["layer_speed_y"] = float(_s38_dec(_s38_field(parts, 2, "0")) or 0)
                except ValueError:
                    pass
            ct = _s38_sub(f, 6)
            order38 = ("enable", "drop", "altrun", "run", "jump", "altjump",
                       "up", "down", "left", "right", "start", "lock_keyboard")
            for i, key in enumerate(order38):
                e["ctrls"][key] = _s38_bool(_s38_field(ct, i))
            eps = _s38_field(f, 7).split("/")
            for item in [x for x in _s38_field(eps, 0).split(":") if x]:
                p = item.split(",")
                sid = _smbx_to_int(p[0], 0) - 1
                if not 0 <= sid < SMBX_SECTION_COUNT:
                    continue
                st = e["sets"][sid]
                stype = _smbx_to_int(_s38_field(p, 1), 0)
                if stype == 1:
                    st["position_left"] = -2
                elif stype == 2:
                    l = _smbx_to_int(_s38_dec(_s38_field(p, 2)), 0)
                    t = _smbx_to_int(_s38_dec(_s38_field(p, 3)), 0)
                    st["position_left"], st["position_top"] = l, t
                    st["position_right"] = l + _smbx_to_int(_s38_dec(_s38_field(p, 4)), 0)
                    st["position_bottom"] = t + _smbx_to_int(_s38_dec(_s38_field(p, 5)), 0)
            for item in [x for x in _s38_field(eps, 1).split(":") if x]:
                p = item.split(",")
                sid = _smbx_to_int(p[0], 0) - 1
                if not 0 <= sid < SMBX_SECTION_COUNT:
                    continue
                btype = _smbx_to_int(_s38_field(p, 1), 0)
                if btype == 1:
                    e["sets"][sid]["background_id"] = -2
                elif btype == 2:
                    e["sets"][sid]["background_id"] = _s38_bg_from(_smbx_to_int(_s38_field(p, 2), 0))
            for item in [x for x in _s38_field(eps, 2).split(":") if x]:
                p = item.split(",")
                sid = _smbx_to_int(p[0], 0) - 1
                if not 0 <= sid < SMBX_SECTION_COUNT:
                    continue
                mtype = _smbx_to_int(_s38_field(p, 1), 0)
                if mtype == 1:
                    e["sets"][sid]["music_id"] = -2
                elif mtype >= 2:
                    e["sets"][sid]["music_id"] = _smbx_to_int(_s38_field(p, 2), 0)
                    e["sets"][sid]["music_file"] = _s38_dec(_s38_field(p, 3))
            eef = _s38_field(f, 8).split("/")
            e["sound_id"] = _smbx_to_int(_s38_field(eef, 0), 0)
            e["end_game"] = _smbx_to_int(_s38_field(eef, 1), 0)
            ene = _s38_field(f, 11).split("/")
            trig = _s38_field(ene, 0).split(",")
            e["trigger"] = _s38_dec(_s38_field(trig, 0))
            e["trigger_timer"] = _s38_ds_from_frames(_smbx_to_int(_s38_field(trig, 1), 0))
            data["events"].append(e)
        else:
            data["raw38a"].append((ident, line))
    return data


def _smbx38a_build(data, raw_lines=()):
    I = lambda v: str(int(v))
    out = ["SMBXFile%d\n" % SMBX38A_FORMAT_VERSION]
    head_line = next((l for k, l in raw_lines if k == "A"), None)
    out.append("A|%d|%s|||\n" % (_smbx_count_stars(data), _s38_enc(data["name"]))
               if head_line is None else head_line.split("|", 3)[0] + "|" +
               "%d|%s|" % (_smbx_count_stars(data), _s38_enc(data["name"])) +
               head_line.split("|", 3)[3] + "\n")
    for p in data["players"]:
        out.append("P%d|%d|%d\n" % (p["id"], p["x"], p["y"]))
    for s in data["sections"]:
        if not _smbx_section_used(s):
            continue
        lx = 1 if s["lock_left"] and not s["lock_right"] else (2 if s["lock_right"] else 0)
        ly = 1 if s["lock_up"] and not s["lock_down"] else (2 if s["lock_down"] else 0)
        out.append("M|%d|%d|%d|%d|%d|%d|%d|%d|%d|%d|%d|%d|%d|%s\n" % (
            s["id"] + 1, s["left"], s["top"], s["right"] - s["left"],
            s["bottom"] - s["top"], int(s["underwater"]), int(s["wrap_h"]),
            int(s["offscreen"]), lx, ly, int(s["wrap_v"]), s["music_id"],
            _s38_bg_to(s["background"]), _s38_enc(s["music_file"])))
    for b in data["blocks"]:
        npc = b["npc_id"]
        cont = "0" if npc == 0 else I(-npc if npc < 0 else npc + 1000)
        out.append("B|%s|%d|%d|%d|%s|%d|%d|%s,%s,%s|%d|%d\n" % (
            _s38_layer_out(b["layer"]), b["id"], b["x"], b["y"], cont,
            int(b["slippery"]), int(b["invisible"]), _s38_enc(b["event_destroy"]),
            _s38_enc(b["event_hit"]), _s38_enc(b["event_emptylayer"]),
            max(0, b["w"]), b["h"]))
    for o in data["bgos"]:
        out.append("T|%s|%d|%d|%d\n" % (_s38_layer_out(o["layer"]), o["id"], o["x"], o["y"]))
    for n in data["npcs"]:
        cont = SMBX38A_CONTAINER_FROM_NPC.get(n["id"], 0)
        nid = n["contents"] if cont else n["id"]
        direct = {-1: 1, 1: 0}.get(n["direct"], -1)
        special = n["special_data"]
        if n["id"] in (15, 39, 86) and n["is_boss"]:
            special = 1
        gen = I(int(n["generator"]))
        if n["generator"]:
            gen += ",%d,%d,0,1,360,10" % (_s38_frames_from_ds(n["generator_period"]),
                                          _s38_gen_code(n["generator_type"],
                                                        n["generator_direct"]))
        out.append("N|%s|%d|%d|%d|%d,%d,%d,%d|%d|%s,%s,%s,%s,,,|%s,|%s|%s\n" % (
            _s38_layer_out(n["layer"]), nid, n["x"], n["y"], direct,
            int(n["friendly"]), int(n["nomove"]), cont, special,
            _s38_enc(n["event_die"]), _s38_enc(n["event_talk"]),
            _s38_enc(n["event_activate"]), _s38_enc(n["event_emptylayer"]),
            _s38_enc(n["attach_layer"]), gen, _s38_enc(n["msg"])))
    for d in data["doors"]:
        odir = {3: 1, 4: 2, 1: 3, 2: 4}.get(d["odirect"], 1)
        out.append("W|%s|%d|%d|%d|%d|%d|%d|%d|%d,,0|%d,%d,%d,0,0,0,0,32|%s|%d|%d|%d|%d|%d|%s\n" % (
            _s38_layer_out(d["layer"]), d["ix"], d["iy"], d["ox"], d["oy"],
            d["type"], d["idirect"], odir, d["stars"], int(d["locked"]),
            int(d["novehicles"]), int(d["allownpc"]), _s38_enc(d["lname"]),
            d["warpto"], int(d["lvl_i"]), d["world_x"], d["world_y"],
            int(d["lvl_o"]), _s38_enc(d["event_enter"])))
    for p in data["physez"]:
        ptype = p["env_type"] + 1
        ptype = {13: 3, 14: 7, 15: 8, 17: 13}.get(ptype, ptype)
        friction = "0.1" if p["env_type"] == 1 else "0.5"
        out.append("Q|%s|%d|%d|%d|%d|%d,%s,-1,0,0|\n" % (
            _s38_layer_out(p["layer"]), p["x"], p["y"], p["w"], p["h"], ptype, friction))
    for l in data["layers"]:
        out.append("L|%s|%d\n" % (_s38_enc(l["name"]), int(not l["hidden"])))
    order38 = ("enable", "drop", "altrun", "run", "jump", "altjump",
               "up", "down", "left", "right", "start", "lock_keyboard")
    for e in data["events"]:
        el = "%d/%s/%s/%s" % (int(e["nosmoke"]),
                              ",".join(_s38_enc(x) for x in e["layers_show"]),
                              ",".join(_s38_enc(x) for x in e["layers_hide"]),
                              ",".join(_s38_enc(x) for x in e["layers_toggle"]))
        elm = ""
        if e["movelayer"]:
            elm = "%s,%s,%s,0" % (_s38_enc(e["movelayer"]),
                                  _smbx_fmt_float(e["layer_speed_x"]),
                                  _smbx_fmt_float(e["layer_speed_y"]))
        epy = ",".join(str(int(e["ctrls"][k])) for k in order38)
        pos, bg, mus = [], [], []
        for st in e["sets"]:
            if st["position_left"] != -1:
                if st["position_left"] == -2:
                    pos.append("%d,1,,,,,0,," % (st["id"] + 1))
                else:
                    pos.append("%d,2,%d,%d,%d,%d,0,," % (
                        st["id"] + 1, st["position_left"], st["position_top"],
                        st["position_right"] - st["position_left"],
                        st["position_bottom"] - st["position_top"]))
            if st["background_id"] != -1:
                bg.append("%d,%d,%d" % (st["id"] + 1, 1 if st["background_id"] == -2 else 2,
                                        _s38_bg_to(st["background_id"]) if st["background_id"] >= 0 else 0))
            if st["music_id"] != -1:
                mus.append("%d,%d,%d,%s" % (st["id"] + 1, 1 if st["music_id"] == -2 else 2,
                                            st["music_id"] if st["music_id"] >= 0 else 0,
                                            _s38_enc(st["music_file"])))
        eps = "%s/%s/%s" % (":".join(pos), ":".join(bg), ":".join(mus))
        ene = "%s,%d/0,0,65,0,0/0/" % (_s38_enc(e["trigger"]),
                                       _s38_frames_from_ds(e["trigger_timer"]))
        out.append("E|%s|%s|%d,|%s|%s|%s|%s|%d/%d|||%s\n" % (
            _s38_enc(e["name"]), _s38_enc(e["msg"]), e["autostart"], el, elm, epy,
            eps, e["sound_id"], e["end_game"], ene))
    for k, l in raw_lines:
        if k != "A":
            out.append(l + "\n")
    return "".join(out)


# ---- neutral data <-> editor model ----
def _smbx_section_origin(sec, idx):
    left = getattr(sec, "size_left", 0)
    top = getattr(sec, "size_top", 0)
    if left == 0 and top == 0:
        left = SMBX_SECTION_ORIGIN_X + SMBX_SECTION_STRIDE * idx
        top = SMBX_SECTION_BOTTOM - sec.height
    return left, top


def _smbx_pick_section(x, y, rects):
    if not rects:
        return 0
    for idx, l, t, r, b in rects:
        if l <= x < r and t <= y < b:
            return idx
    best, best_d = rects[0][0], None
    for idx, l, t, r, b in rects:
        dx = max(l - x, 0, x - r)
        dy = max(t - y, 0, y - b)
        d = dx * dx + dy * dy
        if best_d is None or d < best_d:
            best, best_d = idx, d
    return best


def _smbx_extras_add(sec, key, raw):
    table = getattr(sec, "smbx_extras", None)
    if table is None:
        table = {}
        sec.smbx_extras = table
    table.setdefault(key, []).append(raw)


def _smbx_layer_index(sec, name):
    for i, l in enumerate(sec.layers):
        if l.name == name:
            return i, l
    layer = Layer(name)
    sec.layers.append(layer)
    return len(sec.layers) - 1, layer


def _smbx_event_to_editor(e, eid, name_to_id):
    actions = []
    for n in e["layers_show"]:
        actions.append({"type": "toggle", "layer": n, "show": "1"})
    for n in e["layers_hide"]:
        actions.append({"type": "toggle", "layer": n, "show": "0"})
    for n in e["layers_toggle"]:
        actions.append({"type": "toggle", "layer": n, "show": "toggle"})
    if e["sound_id"]:
        actions.append({"type": "sound", "id": str(e["sound_id"])})
    if e["end_game"]:
        actions.append({"type": "endlevel", "exit": str(e["end_game"])})
    if e["trigger"]:
        tid = name_to_id.get(e["trigger"])
        actions.append({"type": "trigger",
                        "event": str(tid) if tid is not None else e["trigger"],
                        "delay": str(e["trigger_timer"])})
    if e["movelayer"]:
        actions.append({"type": "movelayer", "layer": e["movelayer"], "speed": "1",
                        "targetX": _smbx_fmt_float(e["layer_speed_x"]),
                        "targetY": _smbx_fmt_float(e["layer_speed_y"])})
    for st in e["sets"]:
        if st["music_id"] != -1:
            actions.append({"type": "setmusic", "id": str(st["music_id"]),
                            "file": st["music_file"], "section": str(st["id"])})
    ev = Event(e["name"], str(eid), actions, eid=eid, msg=e["msg"])
    ev.smbx = _smbx_copy(e)
    return ev


def _smbx_event_from_editor(ev, id_to_name, sec_idx, warnings):
    e = _smbx_copy(getattr(ev, "smbx", None) or _smbx_new_event())
    e["name"] = ev.name
    e["msg"] = ev.msg or ""
    e["layers_hide"], e["layers_show"], e["layers_toggle"] = [], [], []
    e["sound_id"] = 0
    e["end_game"] = 0
    e["trigger"], e["trigger_timer"] = "", 0
    e["movelayer"], e["layer_speed_x"], e["layer_speed_y"] = "", 0.0, 0.0
    for st in e["sets"]:
        st["music_id"], st["music_file"] = -1, ""
    for act in ev.actions:
        t = act.get("type")
        if t == "toggle":
            show = str(act.get("show", "1"))
            key = {"1": "layers_show", "0": "layers_hide"}.get(show, "layers_toggle")
            e[key].append(act.get("layer", "Default"))
        elif t == "removelayer":
            e["layers_hide"].append(act.get("layer", "Default"))
        elif t == "sound":
            e["sound_id"] = _smbx_to_int(act.get("id", 0))
        elif t == "endlevel":
            e["end_game"] = _smbx_to_int(act.get("exit", 0))
        elif t == "trigger":
            ref = str(act.get("event", ""))
            name = id_to_name.get(_smbx_to_int(ref, None)) if ref.lstrip("-").isdigit() else ref
            e["trigger"] = name or ""
            e["trigger_timer"] = _smbx_to_int(act.get("delay", 0))
        elif t == "movelayer":
            speed = float(_smbx_to_int(act.get("speed", 1), 1))
            try:
                sx = float(act.get("targetX", 0) or 0)
                sy = float(act.get("targetY", 0) or 0)
            except ValueError:
                sx = sy = 0.0
            e["movelayer"] = act.get("layer", "")
            e["layer_speed_x"] = speed * sx
            e["layer_speed_y"] = speed * sy
        elif t == "setmusic":
            sid = _smbx_to_int(act.get("section", sec_idx), sec_idx)
            if 0 <= sid < SMBX_SECTION_COUNT:
                e["sets"][sid]["music_id"] = _smbx_to_int(act.get("id", 0))
                e["sets"][sid]["music_file"] = act.get("file", "")
        elif t == "text":
            if not e["msg"]:
                e["msg"] = act.get("text", "")
        else:
            warnings.append(f"Event '{ev.name}': action '{t}' has no SMBX equivalent, not saved")
    return e


def _smbx_level_from_data(data, fmt):
    level = Level()
    level.name = data["name"]
    level.stars = data["stars"]
    level.file_format = fmt
    level.smbx38a_extra_lines = list(data.get("raw38a", []))

    used = [s for s in data["sections"] if _smbx_section_used(s)]
    last = max((s["id"] for s in used), default=0)
    level.sections = []
    rects = []
    for i in range(last + 1):
        s = data["sections"][i]
        sec = Section()
        sec.events = []
        if _smbx_section_used(s):
            sec.width = max(GRID_SIZE, s["right"] - s["left"])
            sec.height = max(GRID_SIZE, s["bottom"] - s["top"])
            sec.size_left = s["left"]
            sec.size_top = s["top"]
            sec.bg_color = _smbx_vb_to_rgb(s["bgcolor"])
            sec.bg_type = s["background"]
            sec.music = s["music_id"]
            sec.music_file = s["music_file"]
            rects.append((i, s["left"], s["top"], s["right"], s["bottom"]))
        elif i != 0:
            sec.smbx_unused = True
        sec.smbx_section = _smbx_copy(s)
        if data["layers"]:
            sec.layers = [Layer(l["name"], visible=True, locked=bool(l.get("locked")),
                                hidden=int(bool(l["hidden"]))) for l in data["layers"]]
        sec.smbx_layer_hidden = {l["name"]: bool(l["hidden"]) for l in data["layers"]}
        level.sections.append(sec)

    # events are level-wide in SMBX: every section shares one list
    shared_events = []
    name_to_id = {e["name"]: i for i, e in enumerate(data["events"])}
    for i, e in enumerate(data["events"]):
        shared_events.append(_smbx_event_to_editor(e, i, name_to_id))
    for sec in level.sections:
        sec.events = shared_events

    def evid(name):
        return name_to_id.get(name, -1) if name else -1

    def place(x, y):
        idx = _smbx_pick_section(x, y, rects)
        sec = level.sections[idx]
        ox, oy = _smbx_section_origin(sec, idx) if rects else (0, 0)
        return idx, sec, x - ox, y - oy

    for b in data["blocks"]:
        idx, sec, lx, ly = place(b["x"], b["y"])
        name = TILE_ID_TO_NAME.get(b["id"])
        raw = _smbx_copy(b)
        if name is None:
            sec.smbx_unmapped = getattr(sec, "smbx_unmapped", {"blocks": [], "bgos": [], "npcs": []})
            raw["x"], raw["y"] = lx, ly
            sec.smbx_unmapped["blocks"].append(raw)
            continue
        li, layer = _smbx_layer_index(sec, b["layer"])
        flags = (1 if b["invisible"] else 0) | (2 if b["slippery"] else 0)
        tile = Tile(lx, ly, name, layer=li, event_id=evid(b["event_destroy"]), flags=flags,
                    event_hit=evid(b["event_hit"]),
                    event_layer_empty=evid(b["event_emptylayer"]),
                    contained_npc_id=b["npc_id"], width=b["w"], height=b["h"])
        layer.add_tile(tile)
        _smbx_extras_add(sec, ("block", lx, ly, name), raw)

    for o in data["bgos"]:
        idx, sec, lx, ly = place(o["x"], o["y"])
        name = BGO_ID_TO_NAME.get(o["id"])
        raw = _smbx_copy(o)
        if name is None:
            sec.smbx_unmapped = getattr(sec, "smbx_unmapped", {"blocks": [], "bgos": [], "npcs": []})
            raw["x"], raw["y"] = lx, ly
            sec.smbx_unmapped["bgos"].append(raw)
            continue
        li, layer = _smbx_layer_index(sec, o["layer"])
        layer.bgos.add(BGO(lx, ly, name, layer=li))
        _smbx_extras_add(sec, ("bgo", lx, ly, name), raw)

    for n in data["npcs"]:
        idx, sec, lx, ly = place(n["x"], n["y"])
        name = NPC_ID_TO_NAME.get(n["id"])
        raw = _smbx_copy(n)
        if name is None:
            sec.smbx_unmapped = getattr(sec, "smbx_unmapped", {"blocks": [], "bgos": [], "npcs": []})
            raw["x"], raw["y"] = lx, ly
            sec.smbx_unmapped["npcs"].append(raw)
            continue
        li, layer = _smbx_layer_index(sec, n["layer"])
        flags = (1 if n["friendly"] else 0) | (2 if n["nomove"] else 0) | (4 if n["is_boss"] else 0)
        layer.npcs.add(NPC(lx, ly, name, layer=li, event_id=evid(n["event_activate"]),
                           flags=flags, direction=n["direct"],
                           special_data=n["special_data"],
                           is_not_moving=1 if n["nomove"] else 0,
                           event_die=evid(n["event_die"]), event_talk=evid(n["event_talk"]),
                           event_empty_layer=evid(n["event_emptylayer"])))
        _smbx_extras_add(sec, ("npc", lx, ly, name), raw)

    for i, d in enumerate(data["doors"]):
        idx, sec, lx, ly = place(d["ix"], d["iy"])
        didx, dsec, dx, dy = place(d["ox"], d["oy"])
        w = Warp(id=len(sec.warps), ix=lx, iy=ly, ox=dx, oy=dy,
                 warp_type=d["type"],
                 idirect=SMBX_ENTRANCE_TO_EDITOR.get(d["idirect"], 0),
                 odirect=SMBX_EXIT_TO_EDITOR.get(d["odirect"], 1),
                 layer=d["layer"], event_enter=d["event_enter"] or "-1",
                 event_exit=d["event_exit"] or "-1",
                 origin_section=idx, dest_section=didx)
        w.smbx = _smbx_copy(d)
        sec.warps.append(w)

    for p in data["physez"]:
        idx, sec, lx, ly = place(p["x"], p["y"])
        z = PhysEnvZone(lx, ly, p["w"], p["h"], p["env_type"], zid=len(sec.phys_env_zones))
        z.smbx = _smbx_copy(p)
        sec.phys_env_zones.append(z)

    for p in data["players"]:
        if 1 <= p["id"] <= len(level.character_starts):
            cs = level.character_starts[p["id"] - 1]
            cs.x, cs.y, cs.w, cs.h = p["x"], p["y"], p["w"], p["h"]
        if p["id"] == 1:
            idx, sec, lx, ly = place(p["x"], p["y"])
            sec.start_x, sec.start_y = lx, ly
            sec.player_direction = p.get("direction", 1)
            level.current_section_idx = idx
    return level


def _smbx_data_from_level(level, warnings):
    data = _smbx_new_data()
    data["name"] = level.name
    secs = level.sections[:SMBX_SECTION_COUNT]
    if len(level.sections) > SMBX_SECTION_COUNT:
        warnings.append(f"Only the first {SMBX_SECTION_COUNT} sections fit the format")

    origins = [_smbx_section_origin(sec, i) for i, sec in enumerate(secs)]
    for i, sec in enumerate(secs):
        s = data["sections"][i]
        base = getattr(sec, "smbx_section", None)
        if base:
            s.update(_smbx_copy(base))
            s["id"] = i
        if getattr(sec, "smbx_unused", False):
            s["left"] = s["top"] = s["bottom"] = s["right"] = 0
            continue
        ox, oy = origins[i]
        s["left"], s["top"] = ox, oy
        s["right"], s["bottom"] = ox + sec.width, oy + sec.height
        s["bgcolor"] = _smbx_rgb_to_vb(sec.bg_color)
        s["background"] = int(sec.bg_type)
        s["music_id"] = int(sec.music)
        s["music_file"] = sec.music_file or ""

    # layers (level-wide in SMBX)
    seen = {}
    for sec in secs:
        hidden_tbl = getattr(sec, "smbx_layer_hidden", {})
        for l in sec.layers:
            if l.name in seen:
                continue
            seen[l.name] = True
            data["layers"].append({"name": l.name,
                                   "hidden": bool(l.hidden) or hidden_tbl.get(l.name, False),
                                   "locked": bool(l.locked)})

    # events (level-wide in SMBX): merge section lists, first name wins
    ev_seen_ids, ev_names = set(), set()
    for i, sec in enumerate(secs):
        id_to_name = {ev.id: ev.name for ev in sec.events}
        for ev in sec.events:
            if id(ev) in ev_seen_ids or ev.name in ev_names:
                continue
            ev_seen_ids.add(id(ev))
            ev_names.add(ev.name)
            data["events"].append(_smbx_event_from_editor(ev, id_to_name, i, warnings))

    for i, sec in enumerate(secs):
        if getattr(sec, "smbx_unused", False):
            continue
        ox, oy = origins[i]
        id_to_name = {ev.id: ev.name for ev in sec.events}
        evname = lambda v: id_to_name.get(v, "") if v is not None and v != -1 else ""
        extras = {k: list(v) for k, v in getattr(sec, "smbx_extras", {}).items()}

        def take(key, factory):
            lst = extras.get(key)
            return _smbx_copy(lst.pop(0)) if lst else factory()

        for layer in sec.layers:
            for t in layer.tiles:
                b = take(("block", t.rect.x, t.rect.y, t.tile_type), _smbx_new_block)
                b["x"], b["y"] = t.rect.x + ox, t.rect.y + oy
                b["id"] = TILE_SMBX_IDS.get(t.tile_type, 1)
                b["layer"] = layer.name
                b["invisible"] = bool(t.flags & 1)
                b["slippery"] = bool(t.flags & 2)
                b["event_destroy"] = evname(t.event_id)
                if getattr(t, "event_hit", -1) != -1:
                    b["event_hit"] = evname(t.event_hit)
                if getattr(t, "event_layer_empty", -1) != -1:
                    b["event_emptylayer"] = evname(t.event_layer_empty)
                if getattr(t, "contained_npc_id", 0):
                    b["npc_id"] = t.contained_npc_id
                if getattr(t, "width", GRID_SIZE) != GRID_SIZE:
                    b["w"] = t.width
                if getattr(t, "height", GRID_SIZE) != GRID_SIZE:
                    b["h"] = t.height
                data["blocks"].append(b)
            for o in layer.bgos:
                g = take(("bgo", o.rect.x, o.rect.y, o.bgo_type), _smbx_new_bgo)
                g["x"], g["y"] = o.rect.x + ox, o.rect.y + oy
                g["id"] = BGO_SMBX_IDS.get(o.bgo_type, 5)
                g["layer"] = layer.name
                data["bgos"].append(g)
            for n in layer.npcs:
                d = take(("npc", n.rect.x, n.rect.y, n.npc_type), _smbx_new_npc)
                d["x"], d["y"] = n.rect.x + ox, n.rect.y + oy
                d["id"] = NPC_SMBX_IDS.get(n.npc_type, 1)
                d["direct"] = int(n.direction)
                d["special_data"] = int(n.special_data)
                d["layer"] = layer.name
                d["friendly"] = bool(n.flags & 1)
                d["nomove"] = bool(n.flags & 2) or bool(getattr(n, "is_not_moving", 0))
                d["is_boss"] = bool(n.flags & 4)
                d["event_activate"] = evname(n.event_id)
                if getattr(n, "event_die", -1) != -1:
                    d["event_die"] = evname(n.event_die)
                if getattr(n, "event_talk", -1) != -1:
                    d["event_talk"] = evname(n.event_talk)
                if getattr(n, "event_empty_layer", -1) != -1:
                    d["event_emptylayer"] = evname(n.event_empty_layer)
                data["npcs"].append(d)

        unmapped = getattr(sec, "smbx_unmapped", None)
        if unmapped:
            for kind in ("blocks", "bgos", "npcs"):
                for raw in unmapped[kind]:
                    r = _smbx_copy(raw)
                    r["x"] += ox
                    r["y"] += oy
                    data[kind].append(r)

        for w in sec.warps:
            d = _smbx_copy(getattr(w, "smbx", None) or _smbx_new_door())
            dest = _smbx_to_int(getattr(w, "dest_section", i), i)
            dox, doy = origins[dest] if 0 <= dest < len(origins) else (ox, oy)
            d["ix"] = _smbx_to_int(w.ix) + ox
            d["iy"] = _smbx_to_int(w.iy) + oy
            d["ox"] = _smbx_to_int(w.ox) + dox
            d["oy"] = _smbx_to_int(w.oy) + doy
            d["type"] = _smbx_to_int(w.warp_type)
            d["idirect"] = SMBX_ENTRANCE_FROM_EDITOR.get(_smbx_to_int(w.idirect), 1)
            d["odirect"] = SMBX_EXIT_FROM_EDITOR.get(_smbx_to_int(w.odirect), 1)
            d["layer"] = str(w.layer) if w.layer else "Default"
            d["event_enter"] = "" if str(w.event_enter) == "-1" else str(w.event_enter)
            d["event_exit"] = "" if str(w.event_exit) == "-1" else str(w.event_exit)
            data["doors"].append(d)

        for z in sec.phys_env_zones:
            p = _smbx_copy(getattr(z, "smbx", None) or _smbx_new_phys())
            p["x"], p["y"] = int(z.x) + ox, int(z.y) + oy
            p["w"], p["h"] = int(z.w), int(z.h)
            p["env_type"] = int(z.env_type)
            data["physez"].append(p)

    # player start points
    cur = level.current_section_idx if level.current_section_idx < len(secs) else 0
    csec = secs[cur]
    cox, coy = origins[cur]
    p1 = _smbx_new_player(1)
    p1["x"], p1["y"] = int(csec.start_x) + cox, int(csec.start_y) + coy
    p1["direction"] = csec.player_direction or 1
    data["players"].append(p1)
    cs2 = level.character_starts[1] if len(level.character_starts) > 1 else None
    if cs2 is not None and cs2.w and cs2.h and cs2.x and cs2.y:
        p2 = _smbx_new_player(2)
        p2["x"], p2["y"], p2["w"], p2["h"] = cs2.x, cs2.y, cs2.w, cs2.h
        data["players"].append(p2)
    return data


def _smbx_report(warnings):
    for msg in warnings:
        print("Save warning:", msg)


# ---- legacy MFB readers (files written by earlier builds of this editor) ----
def _read_lvl_mfb_binary(filename):
    level = Level()
    try:
        with open(filename, 'rb') as f:
            magic = f.read(4)
            if magic != b'LVL\x1a':
                print("Not a valid SMBX level file")
                return level
            version = struct.unpack('<I', f.read(4))[0]
            level.name = f.read(32).decode('utf-8', errors='ignore').strip('\x00')
            level.author = f.read(32).decode('utf-8', errors='ignore').strip('\x00')
            level.time_limit = struct.unpack('<I', f.read(4))[0]
            level.stars = struct.unpack('<I', f.read(4))[0]
            flags = struct.unpack('<I', f.read(4))[0]
            level.no_background = bool(flags & 1)
            f.read(128 - 4 - 4 - 32 - 32 - 4 - 4 - 4)

            num_sections = struct.unpack('<I', f.read(4))[0]
            level.sections = []
            for s in range(num_sections):
                section = Section()
                section.width = struct.unpack('<I', f.read(4))[0]
                section.height = struct.unpack('<I', f.read(4))[0]
                bg_r, bg_g, bg_b = struct.unpack('<BBB', f.read(3))
                section.bg_color = (bg_r, bg_g, bg_b)
                f.read(1)  # padding
                section.start_x = struct.unpack('<I', f.read(4))[0]
                section.start_y = struct.unpack('<I', f.read(4))[0]
                section.music = struct.unpack('<I', f.read(4))[0]

                num_blocks = struct.unpack('<I', f.read(4))[0]
                for _ in range(num_blocks):
                    x, y, type_id, layer, event_id, flags = struct.unpack('<IIIIII', f.read(24))
                    if type_id in TILE_ID_TO_NAME:
                        tile = Tile(x, y, TILE_ID_TO_NAME[type_id], layer, event_id, flags)
                        while len(section.layers) <= layer:
                            section.layers.append(Layer(f"Layer {len(section.layers)+1}"))
                        section.layers[layer].add_tile(tile)

                num_bgos = struct.unpack('<I', f.read(4))[0]
                for _ in range(num_bgos):
                    x, y, type_id, layer, flags = struct.unpack('<IIIII', f.read(20))
                    if type_id in BGO_ID_TO_NAME:
                        bgo = BGO(x, y, BGO_ID_TO_NAME[type_id], layer, flags=flags)
                        while len(section.layers) <= layer:
                            section.layers.append(Layer(f"Layer {len(section.layers)+1}"))
                        section.layers[layer].bgos.add(bgo)

                num_npcs = struct.unpack('<I', f.read(4))[0]
                for _ in range(num_npcs):
                    x, y, type_id, layer, event_id, flags, direction, special = struct.unpack('<IIIIIIII', f.read(32))
                    if type_id in NPC_ID_TO_NAME:
                        npc = NPC(x, y, NPC_ID_TO_NAME[type_id], layer, event_id, flags,
                                  direction=1 if direction else -1, special_data=special)
                        while len(section.layers) <= layer:
                            section.layers.append(Layer(f"Layer {len(section.layers)+1}"))
                        section.layers[layer].npcs.add(npc)

                num_warps = struct.unpack('<I', f.read(4))[0]
                for _ in range(num_warps):
                    f.read(64)

                num_events = struct.unpack('<I', f.read(4))[0]
                for _ in range(num_events):
                    name_len = struct.unpack('<B', f.read(1))[0]
                    name = f.read(name_len).decode('utf-8')
                    trigger = struct.unpack('<I', f.read(4))[0]
                    action_count = struct.unpack('<I', f.read(4))[0]
                    for _ in range(action_count):
                        f.read(12)
                    section.events.append(Event(name, str(trigger), [], eid=len(section.events)))

                level.sections.append(section)
            if not level.sections:
                level.sections = [Section()]
    except Exception as e:
        print("Load error:", e)
        if not level.sections:
            level.sections = [Section()]
    return level


def _read_38a_mfb_zip(filename):
    temp_dir = tempfile.mkdtemp(prefix="smbx38a_")
    try:
        with zipfile.ZipFile(filename, "r") as zf:
            zf.extractall(temp_dir)

        level_path = os.path.join(temp_dir, "level.lvl")
        if not os.path.exists(level_path):
            for root, _dirs, files in os.walk(temp_dir):
                if "level.lvl" in files:
                    level_path = os.path.join(root, "level.lvl")
                    break
            else:
                raise FileNotFoundError("No level.lvl found inside .38a archive")

        level = read_lvl(level_path)
        level.luna_config = {}
        base = os.path.dirname(level_path)

        for key, fname in [
            ("layers", "layers.txt"),
            ("events", "events.txt"),
            ("lunadll", "lunadll.txt"),
            ("warps", "warp.txt"),
            ("sounds", "sound.txt"),
            ("settings", "settings.txt"),
        ]:
            p = os.path.join(base, fname)
            if os.path.exists(p):
                with open(p, "r", encoding="utf-8", errors="replace") as fp:
                    level.luna_config[key] = fp.read()

        known = {
            "level.lvl",
            "layers.txt",
            "events.txt",
            "lunadll.txt",
            "warp.txt",
            "sound.txt",
            "settings.txt",
        }
        other = {}
        for walk_root, _dirs, files in os.walk(temp_dir):
            for fn in files:
                if fn in known:
                    continue
                full = os.path.join(walk_root, fn)
                arcname = os.path.relpath(full, temp_dir).replace("\\", "/")
                with open(full, "rb") as fp:
                    other[arcname] = fp.read()
        level.luna_config["other_files"] = other
        return level
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _lvlx_int(el, attr, default=0):
    try:
        return int(el.get(attr, default))
    except (TypeError, ValueError):
        return default


def _read_lvlx_mfb_xml(filename):
    level = Level()
    try:
        tree = ET.parse(filename)
        root = tree.getroot()

        head = root.find("head")
        if head is not None:
            t = head.findtext("title")
            if t is not None:
                level.name = t
            a = head.findtext("author")
            if a is not None:
                level.author = a
            timer_el = head.find("timer")
            level.time_limit = _lvlx_int(timer_el or ET.Element("x"), "value", 300)
            stars_el = head.find("stars")
            level.stars = _lvlx_int(stars_el or ET.Element("x"), "value", 0)

        level.sections = []
        for sec_el in root.findall("section"):
            sec = Section()
            sec.width = _lvlx_int(sec_el, "size_right", 3200)
            sec.height = _lvlx_int(sec_el, "size_bottom", 960)
            sec.music = _lvlx_int(sec_el, "music_id", 1)
            sec.bg_color = (
                _lvlx_int(sec_el, "bgcolor_r", 92),
                _lvlx_int(sec_el, "bgcolor_g", 148),
                _lvlx_int(sec_el, "bgcolor_b", 252),
            )

            for bl in sec_el.findall("block"):
                tid = _lvlx_int(bl, "id")
                x = (_lvlx_int(bl, "x") // GRID_SIZE) * GRID_SIZE
                y = (_lvlx_int(bl, "y") // GRID_SIZE) * GRID_SIZE
                li = _lvlx_int(bl, "layer", 0)
                eid = _lvlx_int(bl, "event_destroy", -1)
                fl = _lvlx_int(bl, "invisible", 0)
                if tid in TILE_ID_TO_NAME:
                    while len(sec.layers) <= li:
                        sec.layers.append(Layer(f"Layer {len(sec.layers)+1}"))
                    sec.layers[li].add_tile(
                        Tile(x, y, TILE_ID_TO_NAME[tid], layer=li, event_id=eid, flags=fl)
                    )

            for bg in sec_el.findall("bgo"):
                tid = _lvlx_int(bg, "id")
                x = (_lvlx_int(bg, "x") // GRID_SIZE) * GRID_SIZE
                y = (_lvlx_int(bg, "y") // GRID_SIZE) * GRID_SIZE
                li = _lvlx_int(bg, "layer", 0)
                if tid in BGO_ID_TO_NAME:
                    while len(sec.layers) <= li:
                        sec.layers.append(Layer(f"Layer {len(sec.layers)+1}"))
                    sec.layers[li].bgos.add(
                        BGO(x, y, BGO_ID_TO_NAME[tid], layer=li, flags=0)
                    )

            for npc_el in sec_el.findall("npc"):
                tid = _lvlx_int(npc_el, "id")
                x = (_lvlx_int(npc_el, "x") // GRID_SIZE) * GRID_SIZE
                y = (_lvlx_int(npc_el, "y") // GRID_SIZE) * GRID_SIZE
                li = _lvlx_int(npc_el, "layer", 0)
                dr = _lvlx_int(npc_el, "direction", 1)
                sp = _lvlx_int(npc_el, "special_data", 0)
                eid = _lvlx_int(npc_el, "event_activate", -1)
                if tid in NPC_ID_TO_NAME:
                    while len(sec.layers) <= li:
                        sec.layers.append(Layer(f"Layer {len(sec.layers)+1}"))
                    face = 1 if dr > 0 else -1
                    sec.layers[li].npcs.add(
                        NPC(
                            x, y, NPC_ID_TO_NAME[tid],
                            layer=li, event_id=eid, flags=0,
                            direction=face, special_data=sp,
                        )
                    )

            for _door in sec_el.findall("door"):
                sec.warps.append(Warp())

            for ev_el in sec_el.findall("event"):
                name = ev_el.get("name", "")
                trig = _lvlx_int(ev_el, "trigger", 0)
                sec.events.append(Event(name, str(trig), [], eid=len(sec.events)))

            level.sections.append(sec)

        if not level.sections:
            level.sections = [Section()]

        sp_el = root.find(".//player_point")
        if sp_el is not None and level.sections:
            level.sections[0].start_x = _lvlx_int(sp_el, "x", level.sections[0].start_x)
            level.sections[0].start_y = _lvlx_int(sp_el, "y", level.sections[0].start_y)
    except Exception as e:
        print("LVLX load error:", e)
        if not level.sections:
            level.sections = [Section()]
    return level


# ---- public entry points (names unchanged) ----
def read_lvl(filename):
    with open(filename, "rb") as f:
        head = f.read(16)
    if head.startswith(b"LVL\x1a"):
        return _read_lvl_mfb_binary(filename)
    text = _smbx_read_text(filename)
    if text.startswith("SMBXFile"):
        return _smbx_level_from_data(_smbx38a_parse(text), "38a")
    try:
        data = _smbx64_parse(text)
    except (ValueError, IndexError) as e:
        raise ValueError(f"Not a valid SMBX 1.x level file: {e}")
    return _smbx_level_from_data(data, "lvl")


def write_lvl(filename, level):
    warnings = []
    data = _smbx_data_from_level(level, warnings)
    _smbx_write_text(filename, _smbx64_build(data), "\r\n")
    _smbx_report(warnings)


def read_38a(filename):
    with open(filename, "rb") as f:
        head = f.read(4)
    if head.startswith(b"PK"):
        return _read_38a_mfb_zip(filename)
    text = _smbx_read_text(filename)
    return _smbx_level_from_data(_smbx38a_parse(text), "38a")


def write_38a(filename, level):
    warnings = []
    data = _smbx_data_from_level(level, warnings)
    raw = getattr(level, "smbx38a_extra_lines", []) or []
    _smbx_write_text(filename, _smbx38a_build(data, raw), "\r\n")
    _smbx_report(warnings)


def read_lvlx(filename):
    text = _smbx_read_text(filename)
    if text.lstrip().startswith("<"):
        return _read_lvlx_mfb_xml(filename)
    return _smbx_level_from_data(_lvlx_parse(text), "lvlx")


def write_lvlx(filename, level):
    warnings = []
    data = _smbx_data_from_level(level, warnings)
    _smbx_write_text(filename, _lvlx_build(data), "\n")
    _smbx_report(warnings)


def detect_format(filename):
    ext = os.path.splitext(filename)[1].lower()
    if ext == ".38a":
        return "38a"
    if ext == ".lvlx":
        return "lvlx"
    try:
        with open(filename, "rb") as f:
            magic = f.read(4)
            if magic == b"LVL\x1a":
                return "lvl"
            f.seek(0)
            if f.read(2) == b"PK":
                return "38a"
            f.seek(0)
            chunk = f.read(256).lstrip(b"\xef\xbb\xbf").lstrip()
            if chunk.startswith(b"SMBXFile"):
                return "38a"
            if chunk[:1].isdigit():
                return "lvl"
            if chunk.startswith(b"<?xml") or chunk.startswith(b"<"):
                return "lvlx"
            first = chunk.split(b"\n", 1)[0].strip()
            if first in (b"HEAD", b"SECTION", b"STARTPOINT", b"BLOCK", b"BGO",
                         b"NPC", b"PHYSICS", b"DOORS", b"LAYERS", b"EVENTS_CLASSIC",
                         b"META_BOOKMARKS", b"META_SYS_CRASH"):
                return "lvlx"
    except OSError:
        pass
    return "unknown"


def smart_read(filename):
    fmt = detect_format(filename)
    if fmt == "38a":
        return read_38a(filename)
    if fmt == "lvlx":
        return read_lvlx(filename)
    return read_lvl(filename)


def smart_write(filename, level):
    ext = os.path.splitext(filename)[1].lower()
    if ext == ".lvlx":
        write_lvlx(filename, level)
    elif ext == ".38a":
        write_38a(filename, level)
    elif ext == ".lvl" and getattr(level, "file_format", None) == "38a":
        write_38a(filename, level)          # SMBX-38A levels also use .lvl
    else:
        write_lvl(filename, level)


# -------------------------
# MENU SYSTEM
# -------------------------
class MenuItem:
    def __init__(self, label, callback=None, shortcut="", checkable=False, checked=False, separator=False):
        self.label = label
        self.callback = callback
        self.shortcut = shortcut
        self.checkable = checkable
        self.checked = checked
        self.separator = separator
        self.enabled = True


class DropMenu:
    ITEM_H = 18
    PAD = 6
    def __init__(self, items):
        self.items = items
        self.hovered = -1
        w = max((FONT_SMALL.size(i.label+("  "+i.shortcut if i.shortcut else ""))[0]+30)
                for i in items if not i.separator)
        self.w = max(140, w)
        self.h = sum(6 if i.separator else self.ITEM_H for i in items) + self.PAD*2

    def draw(self, surf, x, y):
        r = pygame.Rect(x, y, self.w, self.h)
        pygame.draw.rect(surf, SYS_BTN_FACE, r)
        draw_edge(surf, r, raised=True)
        cy = y + self.PAD
        for i, item in enumerate(self.items):
            if item.separator:
                pygame.draw.line(surf, SYS_BTN_DARK, (x+4, cy+3), (x+self.w-4, cy+3))
                cy += 6
                continue
            ir = pygame.Rect(x+2, cy, self.w-4, self.ITEM_H)
            if i == self.hovered and item.enabled:
                pygame.draw.rect(surf, SYS_HIGHLIGHT, ir)
            col = WHITE if i==self.hovered and item.enabled else (GRAY if not item.enabled else SYS_TEXT)
            if item.checkable:
                draw_text(surf, "✓" if item.checked else " ", (x+8, cy+2), col, FONT_SMALL)
            draw_text(surf, item.label, (x+22, cy+2), col, FONT_SMALL)
            if item.shortcut:
                sw = FONT_SMALL.size(item.shortcut)[0]
                draw_text(surf, item.shortcut, (x+self.w-sw-6, cy+2), col, FONT_SMALL)
            cy += self.ITEM_H

    def hit_item(self, pos, ox, oy):
        cy = oy + self.PAD
        for i, item in enumerate(self.items):
            if item.separator:
                cy += 6
                continue
            ir = pygame.Rect(ox+2, cy, self.w-4, self.ITEM_H)
            if ir.collidepoint(pos):
                return i
            cy += self.ITEM_H
        return -1

    def update_hover(self, pos, ox, oy):
        self.hovered = self.hit_item(pos, ox, oy)


class MenuBar:
    BAR_H = MENU_HEIGHT
    def __init__(self, menus_def):
        self.menus = []
        self.open_idx = -1
        x = 4
        for label, items in menus_def:
            w = FONT_MENU.size(label)[0] + 14
            dm = DropMenu(items)
            self.menus.append([label, x, w, dm])
            x += w

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mx, my = event.pos
            if my < self.BAR_H:
                for i, (lbl, bx, bw, dm) in enumerate(self.menus):
                    if bx <= mx < bx+bw:
                        self.open_idx = -1 if self.open_idx == i else i
                        return True
            elif self.open_idx >= 0:
                lbl, bx, bw, dm = self.menus[self.open_idx]
                idx = dm.hit_item(event.pos, bx, self.BAR_H)
                if idx >= 0:
                    item = dm.items[idx]
                    if item.enabled and item.callback:
                        item.callback()
                        if item.checkable:
                            item.checked = not item.checked
                self.open_idx = -1
                return True
            else:
                self.open_idx = -1
        if event.type == pygame.MOUSEMOTION and self.open_idx >= 0:
            lbl, bx, bw, dm = self.menus[self.open_idx]
            dm.update_hover(event.pos, bx, self.BAR_H)
            for i, (l2, bx2, bw2, dm2) in enumerate(self.menus):
                if bx2 <= event.pos[0] < bx2+bw2 and event.pos[1] < self.BAR_H:
                    self.open_idx = i
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.open_idx = -1
        return False

    def draw(self, surf):
        pygame.draw.rect(surf, SYS_BTN_FACE, (0,0,WINDOW_WIDTH,self.BAR_H))
        pygame.draw.line(surf, SYS_BTN_DARK, (0,self.BAR_H-1), (WINDOW_WIDTH,self.BAR_H-1))
        for i, (lbl, bx, bw, dm) in enumerate(self.menus):
            r = pygame.Rect(bx, 1, bw, self.BAR_H-2)
            if i == self.open_idx:
                pygame.draw.rect(surf, SYS_HIGHLIGHT, r)
                draw_text(surf, lbl, (bx+7, 3), WHITE, FONT_MENU)
            else:
                draw_text(surf, lbl, (bx+7, 3), SYS_TEXT, FONT_MENU)
        if self.open_idx >= 0:
            lbl, bx, bw, dm = self.menus[self.open_idx]
            dm.draw(surf, bx, self.BAR_H)


# -------------------------
# TOOLBAR BUTTON
# -------------------------
class ToolbarButton:
    def __init__(self, rect, icon_key, callback=None, tooltip="", toggle=False):
        self.rect = pygame.Rect(rect)
        self.icon_key = icon_key
        self.callback = callback
        self.tooltip = tooltip
        self.hovered = False
        self.pressed = False
        self.toggle = toggle
        self.active = False

    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.pressed and self.rect.collidepoint(event.pos) and self.callback:
                if self.toggle:
                    self.active = not self.active
                self.callback()
            self.pressed = False
        return False

    def draw(self, surf):
        sunken = self.pressed or (self.toggle and self.active)
        if sunken:
            pygame.draw.rect(surf, SYS_BTN_FACE, self.rect)
            pygame.draw.line(surf, SYS_BTN_DARK, self.rect.topleft, self.rect.topright)
            pygame.draw.line(surf, SYS_BTN_DARK, self.rect.topleft, self.rect.bottomleft)
        elif self.hovered:
            pygame.draw.rect(surf, SYS_BTN_FACE, self.rect)
            pygame.draw.line(surf, SYS_BTN_LIGHT, self.rect.topleft, self.rect.topright)
            pygame.draw.line(surf, SYS_BTN_LIGHT, self.rect.topleft, self.rect.bottomleft)
            pygame.draw.line(surf, SYS_BTN_DARK, self.rect.bottomleft, self.rect.bottomright)
            pygame.draw.line(surf, SYS_BTN_DARK, self.rect.topright, self.rect.bottomright)
        else:
            pygame.draw.rect(surf, SYS_BTN_FACE, self.rect)
        fn = ICON_FNS.get(self.icon_key)
        if fn:
            off = (1,1) if sunken else (0,0)
            fn(surf, self.rect.move(off[0], off[1]))


# -------------------------
# SIDEBAR
# -------------------------
class Sidebar:
    def __init__(self):
        self.rect = pygame.Rect(0, CANVAS_Y, SIDEBAR_WIDTH, CANVAS_HEIGHT)
        self.categories = ["Tiles", "BGOs", "NPCs", "Layers"]
        self.current_category = "Tiles"
        self.items = {"Tiles": list(TILE_SMBX_IDS.keys()),
                      "BGOs": list(BGO_SMBX_IDS.keys()),
                      "NPCs": list(NPC_SMBX_IDS.keys()),
                      "Layers": []}
        self.selected_item = 'ground'
        self.tab_h = 20
        self.title_h = 18

    def draw(self, surf, level):
        pygame.draw.rect(surf, SYS_BTN_FACE, self.rect)
        draw_edge(surf, self.rect, raised=False)
        tr = pygame.Rect(self.rect.x+2, self.rect.y+2, self.rect.width-4, self.title_h)
        pygame.draw.rect(surf, SYS_HIGHLIGHT, tr)
        draw_text(surf, "Item Palette", (tr.x+4, tr.y+3), WHITE, FONT_SMALL)
        tab_y = self.rect.y + self.title_h + 2
        tab_w = self.rect.width // len(self.categories)
        for i, cat in enumerate(self.categories):
            r = pygame.Rect(self.rect.x+2+i*tab_w, tab_y, tab_w-2, self.tab_h)
            sel = (cat == self.current_category)
            pygame.draw.rect(surf, SYS_WINDOW if sel else SYS_BTN_FACE, r)
            draw_edge(surf, r, raised=not sel)
            draw_text(surf, cat, r.center, SYS_TEXT, FONT_SMALL, True)
        content = pygame.Rect(self.rect.x+2, tab_y+self.tab_h, self.rect.width-4,
                              self.rect.height-self.title_h-self.tab_h-4)
        pygame.draw.rect(surf, SYS_WINDOW, content)
        if self.current_category == "Layers":
            self._draw_layers(surf, content, level)
        else:
            self._draw_items(surf, content)

    def _draw_items(self, surf, area):
        items = self.items[self.current_category]
        for i, item in enumerate(items):
            r = pygame.Rect(area.x+4+(i%5)*36, area.y+4+(i//5)*36, 32, 32)
            if not area.contains(r):
                continue
            if item == self.selected_item:
                pygame.draw.rect(surf, SYS_HIGHLIGHT2, r.inflate(4,4))
            preview = pygame.Surface((32,32), pygame.SRCALPHA)
            if self.current_category == "Tiles":
                obj = Tile(0, 0, item)
            elif self.current_category == "BGOs":
                obj = BGO(0, 0, item)
            else:
                obj = NPC(0, 0, item)
            preview.blit(obj.image, (0,0))
            surf.blit(preview, r)

    def _draw_layers(self, surf, area, level):
        y = area.y+5
        section = level.current_section()
        for i, layer in enumerate(section.layers):
            r = pygame.Rect(area.x+2, y, area.width-4, 18)
            pygame.draw.rect(surf, SYS_HIGHLIGHT if i==section.current_layer_idx else SYS_WINDOW, r)
            col = WHITE if i==section.current_layer_idx else SYS_TEXT
            draw_text(surf, layer.name, (r.x+5, r.y+1), col, FONT_SMALL)
            pygame.draw.circle(surf, GREEN if layer.visible else RED, (r.right-8, r.centery), 4)
            pygame.draw.rect(surf, GRAY if layer.locked else SYS_BTN_FACE, (r.right-20, r.y+2, 8, 8))
            y += 22

    def handle_click(self, pos, level):
        tab_y = self.rect.y + self.title_h + 2
        tab_w = self.rect.width // len(self.categories)
        for i, cat in enumerate(self.categories):
            r = pygame.Rect(self.rect.x+2+i*tab_w, tab_y, tab_w-2, self.tab_h)
            if r.collidepoint(pos):
                self.current_category = cat
                return True
        content = pygame.Rect(self.rect.x+2, tab_y+self.tab_h, self.rect.width-4,
                              self.rect.height-self.title_h-self.tab_h-4)
        if self.current_category == "Layers":
            y = content.y+5
            section = level.current_section()
            for i, layer in enumerate(section.layers):
                r = pygame.Rect(content.x+2, y, content.width-4, 18)
                if r.collidepoint(pos):
                    if pos[0] > r.right-20:
                        layer.locked = not layer.locked
                    elif pos[0] > r.right-35:
                        layer.visible = not layer.visible
                    else:
                        section.current_layer_idx = i
                    return True
                y += 22
        else:
            items = self.items[self.current_category]
            for i, item in enumerate(items):
                r = pygame.Rect(content.x+4+(i%5)*36, content.y+4+(i//5)*36, 32, 32)
                if r.collidepoint(pos):
                    self.selected_item = item
                    return True
        return False


# -------------------------
# EDITOR
# -------------------------
class Editor:
    def __init__(self, level, screen, initial_path=None):
        self.screen = screen
        self.level = level
        self.camera = Camera(level.current_section().width, level.current_section().height)
        self.playtest_mode = False
        self.player = None
        self.undo_stack = []
        self.redo_stack = []
        self.sidebar = Sidebar()
        self.drag_draw = False
        self.drag_erase = False
        self.current_file = initial_path if initial_path else None
        self.selection = []
        self.clipboard = []
        self.tool = 'pencil'
        self.grid_enabled = True
        self.mouse_pos = (0, 0)
        self.tooltip_text = ""
        self.status_msg = ""
        self._pre_playtest_snapshot = None
        self._panning = False
        self._select_start = None
        self._build_menu()
        self._build_toolbar()

    # -------------------------
    # menu + toolbar setup
    # -------------------------
    def _build_menu(self):
        MI = MenuItem
        file_items = [
            MI("New Level",      self.cmd_new,        "Ctrl+N"),
            MI("Open Level...",  self.cmd_open,       "Ctrl+O"),
            MI("Save",           self.cmd_save,       "Ctrl+S"),
            MI("Save As...",     self.cmd_save_as,    "Ctrl+Shift+S"),
            MI("", separator=True),
            MI("Export as JSON", self.cmd_export_json, ""),
            MI("", separator=True),
            MI("Exit",           self.cmd_exit,       "Alt+F4"),
        ]
        edit_items = [
            MI("Undo",           self.undo,            "Ctrl+Z"),
            MI("Redo",           self.redo,            "Ctrl+Y"),
            MI("", separator=True),
            MI("Cut",            self.cut_selection,   "Ctrl+X"),
            MI("Copy",           self.copy_selection,  "Ctrl+C"),
            MI("Paste",          self.paste_clipboard, "Ctrl+V"),
            MI("Delete",         self.delete_selected, "Del"),
            MI("", separator=True),
            MI("Select All",     self.select_all,      "Ctrl+A"),
            MI("Deselect All",   self.deselect_all,    "Esc"),
        ]
        view_items = [
            MI("Zoom In",        self.cmd_zoom_in,     "Ctrl+="),
            MI("Zoom Out",       self.cmd_zoom_out,    "Ctrl+-"),
            MI("Reset Zoom",     self.cmd_zoom_reset,  "Ctrl+0"),
            MI("", separator=True),
            MI("Toggle Grid",    self.cmd_toggle_grid, "G", checkable=True, checked=True),
            MI("", separator=True),
            MI("Theme: SMB1",    lambda: self.cmd_set_theme('SMB1')),
            MI("Theme: SMB3",    lambda: self.cmd_set_theme('SMB3')),
            MI("Theme: SMW",     lambda: self.cmd_set_theme('SMW')),
        ]
        level_items = [
            MI("Level Properties...", self.cmd_properties, "F4"),
            MI("", separator=True),
            MI("Add Layer",      self.cmd_add_layer,   ""),
            MI("Layer Manager...",self.cmd_layer_manager, ""),
            MI("", separator=True),
            MI("Event Editor...", self.cmd_event_editor, "F6"),
            MI("Warp Editor...",  self.cmd_warp_editor, "F7"),
            MI("", separator=True),
            MI("Set Start Pos",  self.cmd_set_start,   ""),
            MI("Fill BG",        self.cmd_fill_bg,     ""),
            MI("Clear All",      self.cmd_clear_all,   ""),
        ]
        tool_items = [
            MI("Select",  self.set_tool_select, "S"),
            MI("Pencil",  self.set_tool_pencil, "P"),
            MI("Eraser",  self.set_tool_erase,  "E"),
            MI("Fill",    self.set_tool_fill,   "F"),
            MI("", separator=True),
            MI("Event Trigger", self.set_tool_event, "T"),
        ]
        test_items = [
            MI("Playtest",       self.toggle_playtest, "F5"),
            MI("", separator=True),
            MI("Reset Player",   self.cmd_reset_player, ""),
        ]
        help_items = [
            MI("Controls...",    self.cmd_help,        "F1"),
            MI("About...",       self.cmd_about,       ""),
        ]
        self.menubar = MenuBar([
            ("File",  file_items),
            ("Edit",  edit_items),
            ("View",  view_items),
            ("Level", level_items),
            ("Tools", tool_items),
            ("Test",  test_items),
            ("Help",  help_items),
        ])

    def _build_toolbar(self):
        items = [
            ("new",     self.cmd_new,       "New Level (Ctrl+N)"),
            ("open",    self.cmd_open,      "Open Level (Ctrl+O)"),
            ("save",    self.cmd_save,      "Save (Ctrl+S)"),
            None,
            ("undo",    self.undo,          "Undo (Ctrl+Z)"),
            ("redo",    self.redo,          "Redo (Ctrl+Y)"),
            None,
            ("select",  self.set_tool_select,"Select Tool [S]"),
            ("pencil",  self.set_tool_pencil,"Pencil Tool [P]"),
            ("eraser",  self.set_tool_erase, "Eraser Tool [E]"),
            ("fill",    self.set_tool_fill,  "Fill Tool [F]"),
            None,
            ("grid",    self.cmd_toggle_grid,"Toggle Grid [G]", True),
            ("zoom_in", self.cmd_zoom_in,   "Zoom In (Ctrl+=)"),
            ("zoom_out",self.cmd_zoom_out,  "Zoom Out (Ctrl+-)"),
            None,
            ("layer",   self.cmd_layer_manager,"Layer Manager"),
            ("event",   self.cmd_event_editor,"Event Editor [F6]"),
            ("props",   self.cmd_properties,"Level Properties [F4]"),
            None,
            ("play",    self.toggle_playtest,"Playtest [F5]", True),
        ]
        self.toolbar_btns = []
        x = SIDEBAR_WIDTH + 4
        for item in items:
            if item is None:
                x += 8
                continue
            if len(item) == 4:
                ik, cb, tip, tog = item
                self.toolbar_btns.append(ToolbarButton((x, MENU_HEIGHT+2, 22, 22), ik, cb, tip, toggle=tog))
            else:
                ik, cb, tip = item
                self.toolbar_btns.append(ToolbarButton((x, MENU_HEIGHT+2, 22, 22), ik, cb, tip))
            x += 24

    # -------------------------
    # file commands
    # -------------------------
    def cmd_new(self):
        if self.playtest_mode:
            self.toggle_playtest()
        self.level = Level()
        self.current_file = None
        sec = self.level.current_section()
        self.camera = Camera(sec.width, sec.height)
        self.selection = []
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.status_msg = "New level created"

    def cmd_open(self):
        if self.playtest_mode:
            self.toggle_playtest()
        start_dir = os.path.dirname(self.current_file) if self.current_file else None
        path = ask_open_level_path(start_dir)
        if not path:
            return
        try:
            self.level = smart_read(path)
            self.current_file = path
            sec = self.level.current_section()
            self.camera = Camera(sec.width, sec.height)
            self.selection = []
            self.undo_stack.clear()
            self.redo_stack.clear()
            self.status_msg = f"Opened {os.path.basename(path)}"
        except Exception as e:
            MessageBox(self.screen, "Error", f"Failed to open:\n{e}").run()

    def cmd_save(self):
        if self.current_file:
            try:
                smart_write(self.current_file, self.level)
                self.status_msg = f"Saved {os.path.basename(self.current_file)}"
            except Exception as e:
                MessageBox(self.screen, "Error", f"Failed to save:\n{e}").run()
        else:
            self.cmd_save_as()

    def cmd_save_as(self):
        suggested = f"{self.level.name}.lvl"
        start_dir = os.path.dirname(self.current_file) if self.current_file else None
        path = ask_save_level_path(suggested, start_dir)
        if not path:
            return
        try:
            smart_write(path, self.level)
            self.current_file = path
            self.status_msg = f"Saved {os.path.basename(path)}"
        except Exception as e:
            MessageBox(self.screen, "Error", f"Failed to save:\n{e}").run()

    def cmd_export_json(self):
        path = ask_save_json_path(f"{self.level.name}.json")
        if not path:
            return
        try:
            data = {
                "name": self.level.name,
                "author": self.level.author,
                "time_limit": self.level.time_limit,
                "stars": self.level.stars,
                "sections": [],
            }
            for sec in self.level.sections:
                sec_data = {
                    "width": sec.width, "height": sec.height,
                    "bg_color": list(sec.bg_color),
                    "start_x": sec.start_x, "start_y": sec.start_y,
                    "layers": [],
                }
                for layer in sec.layers:
                    layer_data = {
                        "name": layer.name,
                        "tiles": [{"x": t.rect.x, "y": t.rect.y,
                                   "type": t.tile_type} for t in layer.tiles],
                        "bgos": [{"x": b.rect.x, "y": b.rect.y,
                                  "type": b.bgo_type} for b in layer.bgos],
                        "npcs": [{"x": n.rect.x, "y": n.rect.y,
                                  "type": n.npc_type} for n in layer.npcs],
                    }
                    sec_data["layers"].append(layer_data)
                data["sections"].append(sec_data)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            self.status_msg = f"Exported JSON to {os.path.basename(path)}"
        except Exception as e:
            MessageBox(self.screen, "Error", f"JSON export failed:\n{e}").run()

    def cmd_exit(self):
        pygame.event.post(pygame.event.Event(pygame.QUIT))

    # -------------------------
    # undo / redo
    # -------------------------
    def snapshot(self):
        sec = self.level.current_section()
        snap = {"layers": [], "current_layer": sec.current_layer_idx}
        for layer in sec.layers:
            ls = {
                "name": layer.name,
                "visible": layer.visible,
                "locked": layer.locked,
                "tiles": [(t.rect.x, t.rect.y, t.tile_type, t.event_id, t.flags) for t in layer.tiles],
                "bgos": [(b.rect.x, b.rect.y, b.bgo_type, b.event_id, b.flags) for b in layer.bgos],
                "npcs": [(n.rect.x, n.rect.y, n.npc_type, n.event_id, n.flags, n.direction, n.special_data) for n in layer.npcs],
            }
            snap["layers"].append(ls)
        return snap

    def restore_snapshot(self, snap):
        sec = self.level.current_section()
        sec.layers = []
        for ls in snap["layers"]:
            layer = Layer(ls["name"])
            layer.visible = ls["visible"]
            layer.locked = ls["locked"]
            for t in ls["tiles"]:
                tile = Tile(t[0], t[1], t[2], event_id=t[3], flags=t[4])
                layer.add_tile(tile)
            for b in ls["bgos"]:
                layer.bgos.add(BGO(b[0], b[1], b[2], event_id=b[3], flags=b[4]))
            for n in ls["npcs"]:
                layer.npcs.add(NPC(n[0], n[1], n[2], event_id=n[3], flags=n[4],
                                    direction=n[5], special_data=n[6]))
            sec.layers.append(layer)
        sec.current_layer_idx = snap["current_layer"]

    def push_undo(self):
        self.undo_stack.append(self.snapshot())
        if len(self.undo_stack) > 100:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def undo(self):
        if not self.undo_stack:
            return
        self.redo_stack.append(self.snapshot())
        self.restore_snapshot(self.undo_stack.pop())
        self.status_msg = "Undo"

    def redo(self):
        if not self.redo_stack:
            return
        self.undo_stack.append(self.snapshot())
        self.restore_snapshot(self.redo_stack.pop())
        self.status_msg = "Redo"

    # -------------------------
    # clipboard / selection
    # -------------------------
    def _selected_items(self):
        return list(self.selection)

    def copy_selection(self):
        self.clipboard = []
        for obj in self.selection:
            data = {"kind": type(obj).__name__, "x": obj.rect.x, "y": obj.rect.y}
            if isinstance(obj, Tile):
                data["tile_type"] = obj.tile_type
            elif isinstance(obj, BGO):
                data["bgo_type"] = obj.bgo_type
            elif isinstance(obj, NPC):
                data["npc_type"] = obj.npc_type
                data["direction"] = obj.direction
                data["special"] = obj.special_data
            self.clipboard.append(data)
        self.status_msg = f"Copied {len(self.clipboard)} objects"

    def cut_selection(self):
        self.copy_selection()
        self.delete_selected()

    def paste_clipboard(self):
        if not self.clipboard:
            return
        self.push_undo()
        sec = self.level.current_section()
        layer = sec.current_layer()
        for data in self.clipboard:
            kind = data["kind"]
            x = data["x"] + GRID_SIZE
            y = data["y"]
            if kind == "Tile":
                layer.add_tile(Tile(x, y, data["tile_type"]))
            elif kind == "BGO":
                layer.bgos.add(BGO(x, y, data["bgo_type"]))
            elif kind == "NPC":
                layer.npcs.add(NPC(x, y, data["npc_type"],
                                    direction=data.get("direction", 1),
                                    special_data=data.get("special", 0)))
        self.status_msg = f"Pasted {len(self.clipboard)} objects"

    def delete_selected(self):
        if not self.selection:
            return
        self.push_undo()
        for obj in self.selection:
            obj.kill()
        self.selection = []
        self.status_msg = "Deleted"

    def select_all(self):
        sec = self.level.current_section()
        self.selection = []
        for layer in sec.layers:
            if layer.visible:
                self.selection.extend(list(layer.tiles))
                self.selection.extend(list(layer.bgos))
                self.selection.extend(list(layer.npcs))
        self.status_msg = f"Selected {len(self.selection)} objects"

    def deselect_all(self):
        self.selection = []
        self.status_msg = "Deselected"

    # -------------------------
    # view
    # -------------------------
    def cmd_zoom_in(self):
        self.camera.zoom_at(CANVAS_WIDTH / 2, CANVAS_HEIGHT / 2, self.camera.zoom + ZOOM_STEP)

    def cmd_zoom_out(self):
        self.camera.zoom_at(CANVAS_WIDTH / 2, CANVAS_HEIGHT / 2, self.camera.zoom - ZOOM_STEP)

    def cmd_zoom_reset(self):
        self.camera.zoom = 1.0

    def cmd_toggle_grid(self):
        self.grid_enabled = not self.grid_enabled
        self.status_msg = f"Grid {'on' if self.grid_enabled else 'off'}"

    def cmd_set_theme(self, name):
        global current_theme
        current_theme = name
        self.status_msg = f"Theme: {name}"

    # -------------------------
    # level management
    # -------------------------
    def cmd_properties(self):
        PropertiesDialog(self.screen, self.level).run()

    def cmd_add_layer(self):
        name = InputDialog(self.screen, "New Layer", "Layer name:",
                           f"Layer {len(self.level.current_section().layers) + 1}").run()
        if name:
            self.level.current_section().layers.append(Layer(name))

    def cmd_layer_manager(self):
        LayerDialog(self.screen, self.level.current_section()).run()

    def cmd_event_editor(self):
        EventDialog(self.screen, self.level).run()

    def cmd_warp_editor(self):
        WarpDialog(self.screen, self.level).run()

    def cmd_set_start(self):
        sec = self.level.current_section()
        wx, wy = self.camera.screen_to_world(
            self.mouse_pos[0] - CANVAS_X,
            self.mouse_pos[1] - CANVAS_Y,
        )
        sec.start_x = int(wx)
        sec.start_y = int(wy)
        self.status_msg = f"Start set to ({sec.start_x}, {sec.start_y})"

    def cmd_fill_bg(self):
        self.push_undo()
        sec = self.level.current_section()
        layer = sec.current_layer()
        for y in range(0, sec.height, GRID_SIZE):
            for x in range(0, sec.width, GRID_SIZE):
                if (x, y) not in layer.tile_map:
                    layer.add_tile(Tile(x, y, 'ground'))

    def cmd_clear_all(self):
        self.push_undo()
        sec = self.level.current_section()
        for layer in sec.layers:
            layer.tiles.empty()
            layer.bgos.empty()
            layer.npcs.empty()
            layer.tile_map.clear()
        self.selection = []
        self.status_msg = "Cleared all objects"

    # -------------------------
    # tools
    # -------------------------
    def set_tool_select(self):
        self.tool = 'select'
        self.status_msg = "Select tool"

    def set_tool_pencil(self):
        self.tool = 'pencil'
        self.status_msg = "Pencil tool"

    def set_tool_erase(self):
        self.tool = 'eraser'
        self.status_msg = "Eraser tool"

    def set_tool_fill(self):
        self.tool = 'fill'
        self.status_msg = "Fill tool"

    def set_tool_event(self):
        self.tool = 'event'
        self.status_msg = "Event tool"

    def toggle_playtest(self):
        if self.playtest_mode:
            self.playtest_mode = False
            self.player = None
            if self._pre_playtest_snapshot is not None:
                self.restore_snapshot(self._pre_playtest_snapshot)
                self._pre_playtest_snapshot = None
            self.status_msg = "Playtest stopped"
        else:
            self._pre_playtest_snapshot = self.snapshot()
            sec = self.level.current_section()
            self.player = Player(sec.start_x, sec.start_y)
            self.camera = Camera(sec.width, sec.height)
            self.camera.zoom = 1.0
            self.camera.update(self.player)
            self.playtest_mode = True
            self.status_msg = "Playtest — arrows/WASD to move, Space to jump, F5/Esc to stop"

    def cmd_reset_player(self):
        if self.player:
            sec = self.level.current_section()
            self.player.rect.topleft = (sec.start_x, sec.start_y)
            self.player.velocity = pygame.Vector2(0, 0)

    def cmd_help(self):
        msg = (
            "CONTROLS\n"
            "--------- \n"
            "Arrows / WASD .... Move (playtest)\n"
            "Space ............ Jump (playtest)\n"
            "Middle mouse ..... Pan camera\n"
            "Mouse wheel ...... Zoom\n"
            "Ctrl+N/O/S ....... New / Open / Save\n"
            "Ctrl+Z/Y ......... Undo / Redo\n"
            "Ctrl+C/X/V ....... Copy / Cut / Paste\n"
            "Del .............. Delete selected\n"
            "Esc .............. Deselect / Exit playtest\n"
            "G ................ Toggle grid\n"
            "S/P/E/F/T ........ Select/Pencil/Eraser/Fill/Event\n"
            "F4 ............... Level properties\n"
            "F5 ............... Playtest\n"
            "F6 ............... Event editor\n"
            "F7 ............... Warp editor\n"
        )
        MessageBox(self.screen, "Controls", msg).run()

    def cmd_about(self):
        msg = "mariofanbuilder by ac kondo v0.1\n\nSMBX / LunaLua / Moondust level editor.\nBuilt with pygame."
        MessageBox(self.screen, "About", msg).run()

    # -------------------------
    # world <-> screen helpers
    # -------------------------
    def _screen_to_world(self, sx, sy):
        return self.camera.screen_to_world(sx - CANVAS_X, sy - CANVAS_Y)

    def _world_to_screen(self, wx, wy):
        sx, sy = self.camera.world_to_screen(wx, wy)
        return sx + CANVAS_X, sy + CANVAS_Y

    # -------------------------
    # canvas editing
    # -------------------------
    def _snap(self, v):
        return int(v // GRID_SIZE) * GRID_SIZE

    def _place_at(self, wx, wy):
        sec = self.level.current_section()
        layer = sec.current_layer()
        x = self._snap(wx)
        y = self._snap(wy)
        item = self.sidebar.selected_item
        cat = self.sidebar.current_category
        if cat == "Layers":
            return
        self.push_undo()
        if cat == "Tiles":
            existing = layer.tile_map.get((x, y))
            if existing:
                existing.kill()
                layer.tile_map.pop((x, y), None)
            layer.add_tile(Tile(x, y, item))
        elif cat == "BGOs":
            layer.bgos.add(BGO(x, y, item))
        elif cat == "NPCs":
            layer.npcs.add(NPC(x, y, item))
        self.status_msg = f"Placed {item}"

    def _erase_at(self, wx, wy):
        sec = self.level.current_section()
        layer = sec.current_layer()
        x = self._snap(wx)
        y = self._snap(wy)
        removed = False
        existing = layer.tile_map.get((x, y))
        if existing:
            layer.remove_tile(existing)
            existing.kill()
            removed = True
        for group in (layer.bgos, layer.npcs):
            for obj in list(group):
                if obj.rect.x == x and obj.rect.y == y:
                    obj.kill()
                    removed = True
        if removed:
            self.status_msg = "Erased"

    def _fill_at(self, wx, wy):
        sec = self.level.current_section()
        layer = sec.current_layer()
        x = self._snap(wx)
        y = self._snap(wy)
        item = self.sidebar.selected_item
        if self.sidebar.current_category != "Tiles":
            return
        if (x, y) in layer.tile_map:
            return
        self.push_undo()
        fill_type = item
        queue = deque([(x, y)])
        visited = set()
        while queue:
            cx, cy = queue.popleft()
            if (cx, cy) in visited:
                continue
            visited.add((cx, cy))
            if cx < 0 or cy < 0 or cx >= sec.width or cy >= sec.height:
                continue
            if (cx, cy) in layer.tile_map:
                continue
            layer.add_tile(Tile(cx, cy, fill_type))
            for dx, dy in ((GRID_SIZE, 0), (-GRID_SIZE, 0), (0, GRID_SIZE), (0, -GRID_SIZE)):
                queue.append((cx + dx, cy + dy))
        self.status_msg = f"Filled with {fill_type}"

    def _select_at(self, wx, wy):
        x = self._snap(wx)
        y = self._snap(wy)
        self.selection = []
        sec = self.level.current_section()
        for layer in sec.layers:
            if not layer.visible:
                continue
            t = layer.tile_map.get((x, y))
            if t:
                self.selection.append(t)
                return
            for grp in (layer.bgos, layer.npcs):
                for obj in grp:
                    if obj.rect.collidepoint((wx, wy)):
                        self.selection.append(obj)
                        return

    def _place_event_at(self, wx, wy):
        # Event tool: click an object to see/set its event_id
        self._select_at(wx, wy)
        if not self.selection:
            return
        obj = self.selection[0]
        cur = str(getattr(obj, "event_id", -1))
        res = InputDialog(self.screen, "Event ID", "Event ID:", cur).run()
        if res is not None:
            try:
                obj.event_id = int(res)
                self.status_msg = f"Event ID set to {res}"
            except ValueError:
                pass

    # -------------------------
    # event handling
    # -------------------------
    def handle_event(self, event):
        # playtest mode has priority
        if self.playtest_mode:
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_F5, pygame.K_ESCAPE):
                    self.toggle_playtest()
                    return
            if event.type == pygame.MOUSEMOTION:
                self.mouse_pos = event.pos
            return

        # menus
        if self.menubar.handle_event(event):
            return

        # toolbar
        for btn in self.toolbar_btns:
            if btn.handle_event(event):
                self.status_msg = btn.tooltip
                return

        # sidebar
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.sidebar.rect.collidepoint(event.pos):
                self.sidebar.handle_click(event.pos, self.level)
                return

        # keyboard shortcuts
        if event.type == pygame.KEYDOWN:
            mods = pygame.key.get_mods()
            ctrl = bool(mods & pygame.KMOD_CTRL)
            shift = bool(mods & pygame.KMOD_SHIFT)
            if ctrl and event.key == pygame.K_n:
                self.cmd_new()
            elif ctrl and event.key == pygame.K_o:
                self.cmd_open()
            elif ctrl and event.key == pygame.K_s:
                if shift:
                    self.cmd_save_as()
                else:
                    self.cmd_save()
            elif ctrl and event.key == pygame.K_z:
                self.undo()
            elif ctrl and event.key == pygame.K_y:
                self.redo()
            elif ctrl and event.key == pygame.K_c:
                self.copy_selection()
            elif ctrl and event.key == pygame.K_x:
                self.cut_selection()
            elif ctrl and event.key == pygame.K_v:
                self.paste_clipboard()
            elif ctrl and event.key == pygame.K_a:
                self.select_all()
            elif ctrl and event.key in (pygame.K_EQUALS, pygame.K_PLUS):
                self.cmd_zoom_in()
            elif ctrl and event.key == pygame.K_MINUS:
                self.cmd_zoom_out()
            elif ctrl and event.key == pygame.K_0:
                self.cmd_zoom_reset()
            elif event.key == pygame.K_DELETE:
                self.delete_selected()
            elif event.key == pygame.K_ESCAPE:
                self.deselect_all()
            elif event.key == pygame.K_g:
                self.cmd_toggle_grid()
            elif event.key == pygame.K_s:
                self.set_tool_select()
            elif event.key == pygame.K_p:
                self.set_tool_pencil()
            elif event.key == pygame.K_e:
                self.set_tool_erase()
            elif event.key == pygame.K_f:
                self.set_tool_fill()
            elif event.key == pygame.K_t:
                self.set_tool_event()
            elif event.key == pygame.K_F5:
                self.toggle_playtest()
            elif event.key == pygame.K_F4:
                self.cmd_properties()
            elif event.key == pygame.K_F6:
                self.cmd_event_editor()
            elif event.key == pygame.K_F7:
                self.cmd_warp_editor()
            elif event.key == pygame.K_F1:
                self.cmd_help()
            return

        canvas_rect = pygame.Rect(CANVAS_X, CANVAS_Y, CANVAS_WIDTH, CANVAS_HEIGHT)

        if event.type == pygame.MOUSEMOTION:
            self.mouse_pos = event.pos
            if self._panning or (event.buttons[1]):
                self.camera.move(event.rel[0], event.rel[1])
            if self.drag_draw and canvas_rect.collidepoint(event.pos):
                wx, wy = self._screen_to_world(event.pos[0], event.pos[1])
                self._place_at(wx, wy)
            if self.drag_erase and canvas_rect.collidepoint(event.pos):
                wx, wy = self._screen_to_world(event.pos[0], event.pos[1])
                self._erase_at(wx, wy)

        elif event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 2:
                self._panning = True
            elif event.button == 1 and canvas_rect.collidepoint(event.pos):
                wx, wy = self._screen_to_world(event.pos[0], event.pos[1])
                if self.tool == 'pencil':
                    self._place_at(wx, wy)
                    self.drag_draw = True
                elif self.tool == 'eraser':
                    self._erase_at(wx, wy)
                    self.drag_erase = True
                elif self.tool == 'fill':
                    self._fill_at(wx, wy)
                elif self.tool == 'select':
                    self._select_at(wx, wy)
                elif self.tool == 'event':
                    self._place_event_at(wx, wy)

        elif event.type == pygame.MOUSEBUTTONUP:
            if event.button == 1:
                self.drag_draw = False
                self.drag_erase = False
            elif event.button == 2:
                self._panning = False

        elif event.type == pygame.MOUSEWHEEL:
            if canvas_rect.collidepoint(self.mouse_pos):
                mx, my = self.mouse_pos
                new_zoom = self.camera.zoom + event.y * ZOOM_STEP
                self.camera.zoom_at(mx - CANVAS_X, my - CANVAS_Y, new_zoom)

    # -------------------------
    # update
    # -------------------------
    def update(self):
        if self.playtest_mode and self.player:
            sec = self.level.current_section()
            solid_tiles = sec.get_solid_tiles()
            npc_group = pygame.sprite.Group()
            for layer in sec.layers:
                if layer.visible:
                    npc_group.add(layer.npcs)
            self.player.update(solid_tiles, npc_group, sec.events)
            for npc in list(npc_group):
                npc.update(solid_tiles, self.player, sec.events)
            if self.player.rect.top > sec.height + 64:
                self.cmd_reset_player()
            self.camera.update(self.player)

    # -------------------------
    # draw
    # -------------------------
    def draw(self):
        self.screen.fill(SYS_BG)
        self._draw_canvas()
        self._draw_sidebar()
        self._draw_toolbar()
        self.menubar.draw(self.screen)
        self._draw_statusbar()

    def _draw_canvas(self):
        canvas = pygame.Rect(CANVAS_X, CANVAS_Y, CANVAS_WIDTH, CANVAS_HEIGHT)
        sec = self.level.current_section()
        # background
        pygame.draw.rect(self.screen, sec.bg_color, canvas)

        # clip everything to canvas
        old_clip = self.screen.get_clip()
        self.screen.set_clip(canvas)

        # grid
        if self.grid_enabled and not self.playtest_mode:
            step = GRID_SIZE * self.camera.zoom
            if step >= 4:
                first_x = -(self.camera.x * self.camera.zoom) % step
                x = CANVAS_X + first_x
                while x < CANVAS_X + CANVAS_WIDTH:
                    pygame.draw.line(self.screen, (30, 30, 30),
                                     (x, CANVAS_Y), (x, CANVAS_Y + CANVAS_HEIGHT))
                    x += step
                first_y = -(self.camera.y * self.camera.zoom) % step
                y = CANVAS_Y + first_y
                while y < CANVAS_Y + CANVAS_HEIGHT:
                    pygame.draw.line(self.screen, (30, 30, 30),
                                     (CANVAS_X, y), (CANVAS_X + CANVAS_WIDTH, y))
                    y += step

        # draw level objects
        def blit_obj(obj, img=None):
            img = img or obj.image
            sx, sy = self.camera.world_to_screen(obj.rect.x, obj.rect.y)
            sx += CANVAS_X
            sy += CANVAS_Y
            if sx > CANVAS_X + CANVAS_WIDTH or sy > CANVAS_Y + CANVAS_HEIGHT:
                return
            if sx + GRID_SIZE * self.camera.zoom < CANVAS_X:
                return
            if sy + GRID_SIZE * self.camera.zoom < CANVAS_Y:
                return
            size = int(GRID_SIZE * self.camera.zoom)
            if size < 1:
                return
            scaled = pygame.transform.scale(img, (size, size)) if size != img.get_width() else img
            self.screen.blit(scaled, (int(sx), int(sy)))

        for layer in sec.layers:
            if not layer.visible:
                continue
            for obj in layer.bgos:
                blit_obj(obj)
            for obj in layer.tiles:
                blit_obj(obj)
            for obj in layer.npcs:
                blit_obj(obj)

        # selection highlight
        for obj in self.selection:
            sx, sy = self.camera.world_to_screen(obj.rect.x, obj.rect.y)
            sx += CANVAS_X
            sy += CANVAS_Y
            size = GRID_SIZE * self.camera.zoom
            pygame.draw.rect(self.screen, SYS_HIGHLIGHT2,
                             (sx, sy, size, size), 2)

        # warp markers
        for w in sec.warps:
            for wx, wy in ((w.ix, w.iy), (w.ox, w.oy)):
                sx, sy = self.camera.world_to_screen(wx, wy)
                sx += CANVAS_X
                sy += CANVAS_Y
                size = GRID_SIZE * self.camera.zoom
                pygame.draw.rect(self.screen, (0, 255, 255), (sx, sy, size, size), 2)

        # start marker
        sx, sy = self.camera.world_to_screen(sec.start_x, sec.start_y)
        sx += CANVAS_X
        sy += CANVAS_Y
        size = GRID_SIZE * self.camera.zoom
        pygame.draw.rect(self.screen, (255, 0, 255), (sx, sy, size, size), 2)
        draw_text(self.screen, "START", (sx, sy - 14), (255, 0, 255), FONT_SMALL)

        # player in playtest
        if self.playtest_mode and self.player:
            px, py = self.camera.world_to_screen(self.player.rect.x, self.player.rect.y)
            px += CANVAS_X
            py += CANVAS_Y
            size = int(GRID_SIZE * self.camera.zoom)
            img = pygame.transform.scale(self.player.image, (size, size))
            self.screen.blit(img, (int(px), int(py)))

        # preview cursor
        if not self.playtest_mode:
            mx, my = self.mouse_pos
            if canvas.is_colliding if False else canvas.collidepoint(mx, my):
                wx, wy = self._screen_to_world(mx, my)
                gx = self._snap(wx)
                gy = self._snap(wy)
                sx, sy = self.camera.world_to_screen(gx, gy)
                sx += CANVAS_X
                sy += CANVAS_Y
                size = GRID_SIZE * self.camera.zoom
                pygame.draw.rect(self.screen, (255, 255, 255), (sx, sy, size, size), 1)

        self.screen.set_clip(old_clip)

    def _draw_sidebar(self):
        self.sidebar.draw(self.screen, self.level)

    def _draw_toolbar(self):
        bar = pygame.Rect(0, MENU_HEIGHT, WINDOW_WIDTH, TOOLBAR_HEIGHT)
        pygame.draw.rect(self.screen, SYS_BTN_FACE, bar)
        pygame.draw.line(self.screen, SYS_BTN_DARK,
                         (0, MENU_HEIGHT + TOOLBAR_HEIGHT - 1),
                         (WINDOW_WIDTH, MENU_HEIGHT + TOOLBAR_HEIGHT - 1))
        for btn in self.toolbar_btns:
            btn.draw(self.screen)

    def _draw_statusbar(self):
        bar = pygame.Rect(0, WINDOW_HEIGHT - STATUSBAR_HEIGHT,
                          WINDOW_WIDTH, STATUSBAR_HEIGHT)
        pygame.draw.rect(self.screen, SYS_BTN_FACE, bar)
        pygame.draw.line(self.screen, SYS_BTN_DARK,
                         (0, bar.y), (WINDOW_WIDTH, bar.y))
        # left: status message / tool
        text = self.status_msg or f"Tool: {self.tool}"
        draw_text(self.screen, text, (6, bar.y + 5), SYS_TEXT, FONT_SMALL)
        # right: coords + zoom
        sec = self.level.current_section()
        wx, wy = self._screen_to_world(self.mouse_pos[0], self.mouse_pos[1])
        gx = int(wx // GRID_SIZE)
        gy = int(wy // GRID_SIZE)
        info = f"({gx},{gy})  zoom {self.camera.zoom:.2f}x  Tiles:{sum(len(l.tiles) for l in sec.layers)}"
        if self.current_file:
            info += f"  |  {os.path.basename(self.current_file)}"
        tw = FONT_SMALL.size(info)[0]
        draw_text(self.screen, info, (WINDOW_WIDTH - tw - 8, bar.y + 5), SYS_TEXT, FONT_SMALL)


# -------------------------
# MAIN LOOP
# -------------------------
def main():
    screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
    pygame.display.set_caption("mariofanbuilder by ac kondo v0.1")
    clock = pygame.time.Clock()

    level = Level()
    initial_path = None
    if len(sys.argv) > 1:
        initial_path = sys.argv[1]
        if os.path.exists(initial_path):
            try:
                level = smart_read(initial_path)
            except Exception as e:
                print(f"Failed to load {initial_path}: {e}")
                initial_path = None

    editor = Editor(level, screen, initial_path)
    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            else:
                editor.handle_event(event)
        editor.update()
        editor.draw()
        pygame.display.flip()
        clock.tick(FPS)
    pygame.quit()


if __name__ == "__main__":
    main()