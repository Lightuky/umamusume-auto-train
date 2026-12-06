"""Calibrate GM lobby fragment slot centers from lobby_tree-half-full.png."""
import os
import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = os.path.join(ROOT, "assets", "grandmasters", "lobby_tree-half-full.png")
img = cv2.imread(path)
h, w = img.shape[:2]
print("size", w, h)

# From contour pass: first four filled slots form a 2x2 grid around these centers.
base = [
  (44, 360),
  (96, 360),
  (44, 411),
  (96, 411),
]
dx = 52
dy = 51
slots = []
for row in range(4):
  for col in range(2):
    x = 44 + col * dx
    y = 360 + row * dy
    slots.append((x, y))

print("proposed local slots (x,y) in lobby image:")
for i, (x, y) in enumerate(slots, 1):
  print(i, x, y)


def sample_ring_bgr(img, x, y, radius=12):
  """Average saturated pixels on a ring so we avoid white icon centers."""
  h, w = img.shape[:2]
  samples = []
  for ang in range(0, 360, 15):
    rad = np.deg2rad(ang)
    sx = int(round(x + radius * np.cos(rad)))
    sy = int(round(y + radius * np.sin(rad)))
    if 0 <= sx < w and 0 <= sy < h:
      bgr = img[sy, sx]
      # keep colorful / mid-value pixels
      mx, mn = int(bgr.max()), int(bgr.min())
      if mx - mn > 25 and 40 < mx < 250:
        samples.append(bgr.astype(np.int32))
  if not samples:
    return img[y, x].tolist()
  mean = np.mean(samples, axis=0)
  return [int(v) for v in mean]


def classify(bgr):
  b, g, r = bgr
  # Heuristic in BGR
  if r > 180 and g < 140 and b < 160:
    return "red"
  if b > 160 and r < 140:
    return "blue"
  if r > 180 and g > 160 and b < 120:
    return "yellow"
  if abs(int(r) - int(g)) < 25 and abs(int(g) - int(b)) < 25:
    return "empty"
  # fallback by dominant channel
  if r >= g and r >= b:
    return "red" if r - b > 40 else "yellow"
  if b >= r and b >= g:
    return "blue"
  if g >= r and g >= b:
    return "yellow"
  return "empty"


print("\nring samples:")
for i, (x, y) in enumerate(slots, 1):
  bgr = sample_ring_bgr(img, x, y, radius=14)
  rgb = (bgr[2], bgr[1], bgr[0])
  print(i, (x, y), "BGR", bgr, "RGB", rgb, "->", classify(bgr))

# Also try radius sweep for best separation
print("\nradius sweep for slot1-4:")
for rad in (8, 10, 12, 14, 16, 18):
  labels = []
  rgbs = []
  for x, y in slots[:4]:
    bgr = sample_ring_bgr(img, x, y, radius=rad)
    labels.append(classify(bgr))
    rgbs.append((bgr[2], bgr[1], bgr[0]))
  print(rad, labels, rgbs)

ann = img.copy()
for i, (x, y) in enumerate(slots, 1):
  color = (0, 255, 0) if i <= 4 else (255, 0, 0)
  cv2.circle(ann, (x, y), 10, color, 2)
  cv2.putText(ann, str(i), (x - 5, y - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
out_dir = os.path.join(ROOT, "devtools", "gm_captures")
os.makedirs(out_dir, exist_ok=True)
out = os.path.join(out_dir, "lobby_slots_calibrated.png")
cv2.imwrite(out, ann)
print("wrote", out)

# Expected from description: 1 blue, 2 red, 3 blue, 4 yellow, 5-8 empty
