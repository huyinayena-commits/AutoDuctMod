import pyqtgraph as pg
import numpy as np

app = pg.mkQApp()
img = np.zeros((10, 10, 3), dtype=np.uint8)
img[2, 8] = [255, 0, 0] # x=2, y=8

# If x=2, y=8 is drawn at top left or bottom left?
ii = pg.ImageItem(img)
print(ii.boundingRect())
