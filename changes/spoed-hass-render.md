### The panel no longer keeps Chrome busy on a Home Assistant with many sensors

- Home Assistant hands the panel a new state of all entities on every change of any entity, with many sensors several times a second. The panel redrew itself completely each time, and each redraw cost about 30 ms (Why this plan created a new date formatter per quarter). Together the page stopped responding.
- The panel now redraws only for changes that matter to it (ZEPHYR's own data, language, theme, user); a change of other entities alone redraws at most every 5 seconds. A redraw costs about 4 ms instead of 30.
