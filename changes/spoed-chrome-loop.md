### The panel no longer freezes Chrome on the Now tab

- The house picture measured where its boxes are right after each update and stored that, which gave the next update. When two positions kept alternating (rounding at some zoom levels or screen scales in Chrome), this never stopped: the page did not respond and its memory grew until Chrome gave up.
- The picture now measures at most once per frame, recognises two positions that keep swapping, and measures at most ten times a second; it then keeps its last layout and writes one warning in the browser console.
