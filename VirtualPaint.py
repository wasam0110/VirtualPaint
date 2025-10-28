import cv2
import mediapipe as mp
import numpy as np
import tkinter as tk
from tkinter import ttk
from tkinter import filedialog
from PIL import Image, ImageTk
import time

# Setup MediaPipe
mp_hands = mp.solutions.hands
hands = mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.6, min_tracking_confidence=0.5)
mp_draw = mp.solutions.drawing_utils

# Camera (Windows DirectShow backend)
cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
if not cap.isOpened():
    raise RuntimeError("Camera not found or in use. Close other apps or change backend/index.")

# App state
colors = {"Red": (0,0,255), "Green": (0,255,0), "Blue": (255,0,0), "Yellow": (0,255,255), "Eraser": (0,0,0)}
current_color_name = "Red"
current_color = colors[current_color_name]
brush_size = 7
canvas_img = None
prev_x, prev_y = 0, 0
mode = "draw"

# Tkinter window
root = tk.Tk()
root.title("Virtual Painter - One File")
root.resizable(False, False)

# Left: video display; Right: toolbar
video_w, video_h = 960, 540
video_frame = ttk.Frame(root)
video_frame.grid(row=0, column=0, padx=8, pady=8)
tool_frame = ttk.Frame(root)
tool_frame.grid(row=0, column=1, sticky="ns", padx=8, pady=8)

lbl_video = tk.Label(video_frame)
lbl_video.pack()

# Toolbar elements
lbl_tools = ttk.Label(tool_frame, text="Tools", font=("Segoe UI", 12, "bold"))
lbl_tools.pack(pady=(0,8))

color_buttons = {}
for name in ["Red","Green","Blue","Yellow","Eraser"]:
    btn = tk.Button(tool_frame, text=name, width=12, relief="raised")
    btn.pack(pady=6)
    color_buttons[name] = btn

def set_color(name):
    global current_color_name, current_color
    current_color_name = name
    current_color = colors[name]

for name, btn in color_buttons.items():
    btn.config(command=lambda n=name: set_color(n))

ttk.Separator(tool_frame, orient="horizontal").pack(fill="x", pady=8)

lbl_brush = ttk.Label(tool_frame, text="Brush Size")
lbl_brush.pack()
brush_slider = ttk.Scale(tool_frame, from_=3, to=50, orient="horizontal")
brush_slider.set(7)
brush_slider.pack(fill="x", padx=6, pady=6)

def update_brush(*args):
    global brush_size
    brush_size = int(float(brush_slider.get()))
brush_slider.config(command=update_brush)

ttk.Separator(tool_frame, orient="horizontal").pack(fill="x", pady=8)

btn_clear = ttk.Button(tool_frame, text="Clear Canvas")
btn_clear.pack(fill="x", pady=6)

btn_save = ttk.Button(tool_frame, text="Save Drawing")
btn_save.pack(fill="x", pady=6)

btn_exit = ttk.Button(tool_frame, text="Exit")
btn_exit.pack(fill="x", pady=20)

lbl_mode = ttk.Label(tool_frame, text=f"Mode: {mode}")
lbl_mode.pack(pady=6)

# Button callbacks
def clear_canvas():
    global canvas_img
    if canvas_img is not None:
        canvas_img[:] = 0

def save_drawing():
    global canvas_img
    if canvas_img is None:
        return
    combined = current_display_image.copy()
    overlay = cv2.addWeighted(combined, 0.5, canvas_img, 0.5, 0)
    filename = filedialog.asksaveasfilename(defaultextension=".png",
                                            filetypes=[("PNG files","*.png"),("All files","*.*")],
                                            initialfile=f"drawing_{int(time.time())}.png")
    if filename:
        cv2.imwrite(filename, overlay)
        print("Saved:", filename)

def exit_app():
    root.quit()

btn_clear.config(command=clear_canvas)
btn_save.config(command=save_drawing)
btn_exit.config(command=exit_app)

# helper: count raised fingers (simple)
def count_fingers(hand_landmarks):
    tips = [4,8,12,16,20]
    fingers = []
    if hand_landmarks.landmark[tips[0]].x < hand_landmarks.landmark[tips[0]-1].x:
        fingers.append(1)
    else:
        fingers.append(0)
    for i in range(1,5):
        if hand_landmarks.landmark[tips[i]].y < hand_landmarks.landmark[tips[i]-2].y:
            fingers.append(1)
        else:
            fingers.append(0)
    return fingers.count(1)

# main loop: capture, process, draw, update UI
current_display_image = None

def update_frame():
    global canvas_img, prev_x, prev_y, mode, current_display_image, brush_size, current_color

    ret, frame = cap.read()
    if not ret:
        root.after(10, update_frame)
        return

    frame = cv2.flip(frame, 1)
    frame = cv2.resize(frame, (video_w, video_h))
    if canvas_img is None:
        canvas_img = np.zeros_like(frame)

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    results = hands.process(rgb)

    if results.multi_hand_landmarks:
        for hand_landmarks in results.multi_hand_landmarks:
            mp_draw.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)
            h, w, _ = frame.shape
            x = int(hand_landmarks.landmark[8].x * w)
            y = int(hand_landmarks.landmark[8].y * h)

            fingers = count_fingers(hand_landmarks)

            if fingers == 1:  # draw with index finger
                mode = "draw"
                if prev_x == 0 and prev_y == 0:
                    prev_x, prev_y = x, y
                cv2.line(canvas_img, (prev_x, prev_y), (x, y),
                         (0,0,0) if current_color_name=="Eraser" else current_color,
                         brush_size)
                prev_x, prev_y = x, y

            elif fingers == 2:  # color select by hovering over small palette (left-top)
                mode = "color-select"
                prev_x, prev_y = 0, 0
                # If finger tip hovers top-left palette area, switch color
                if y < 80:
                    seg = x // 192
                    names = ["Red","Green","Blue","Yellow","Eraser"]
                    if seg < len(names):
                        set_color(names[seg])

            elif fingers == 3:  # erase with finger as eraser
                mode = "erase"
                prev_x, prev_y = 0, 0
                cv2.circle(canvas_img, (x, y), brush_size*2, (0,0,0), -1)

            elif fingers == 5:
                mode = "clear"
                clear_canvas()
                prev_x, prev_y = 0, 0

            else:
                prev_x, prev_y = 0, 0

    # build header palette overlay
    overlay = frame.copy()
    seg_w = video_w // 5
    names = ["Red","Green","Blue","Yellow","Eraser"]
    for i, name in enumerate(names):
        x1 = i * seg_w
        x2 = (i+1) * seg_w
        col = colors[name]
        cv2.rectangle(overlay, (x1,0), (x2,70), col, -1)
        if name == current_color_name:
            cv2.rectangle(overlay, (x1,0), (x2,70), (255,255,255), 3)
        cv2.putText(overlay, name, (x1+10,46), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0,0,0), 2)

    # combine overlay semi-transparent
    frame = cv2.addWeighted(overlay, 0.35, frame, 0.65, 0)

    # merge canvas and frame
    combined = cv2.addWeighted(frame, 0.6, canvas_img, 0.4, 0)
    current_display_image = combined.copy()

    # show mode & brush size
    cv2.rectangle(combined, (10, video_h-60), (290, video_h-10), (30,30,30), -1)
    cv2.putText(combined, f"Mode: {mode}", (20, video_h-30), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                (255,255,255), 2)
    cv2.putText(combined, f"Brush: {brush_size}", (160, video_h-30), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                (255,255,255), 2)

    # convert to PhotoImage for tkinter
    img_rgb = cv2.cvtColor(combined, cv2.COLOR_BGR2RGB)
    img_pil = Image.fromarray(img_rgb)
    img_tk = ImageTk.PhotoImage(image=img_pil)

    lbl_video.imgtk = img_tk
    lbl_video.configure(image=img_tk)

    root.after(10, update_frame)

# initialize brush slider and run
def sync_brush():
    brush_slider.set(brush_size)
    root.after(200, sync_brush)

sync_brush()
update_frame()
root.protocol("WM_DELETE_WINDOW", exit_app)
root.mainloop()

cap.release()
cv2.destroyAllWindows()
