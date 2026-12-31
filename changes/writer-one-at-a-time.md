### One write to a set at a time, and an unexpected write error no longer stops the commands

- A direct write (a measurement, the test command, off-grid, leaving live mode) and the regular commands now wait for each other. Before, both could be sent to the set at the same moment, and an older command could arrive last and stay on the set.
- An unexpected error while writing (not an answer from the set itself) is counted as a failed write. Before, it ended the sending of commands until the next new one.
