### Energy available per set follows the battery again

- The per-set sensors *Energy available* and *Energy to full* now update when ZEPHYR recomputes them, not only at the set's next report. Because of a wrong comparison they could show *unknown* or an old value for a while, especially just after a start.
