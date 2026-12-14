### Use per consumer calculated back per hour, and fewer marks under the days

- The use and costs per consumer now also cover the days before the update: once per consumer (again after a new energy counter), ZEPHYR fills the days it misses this year from the counter's hourly statistics, priced with the cost log's quarters of each hour. A day already counted per quarter is never changed. It runs in the background, a month at a time, and logs the number of days per consumer. Such days are marked as calculated back per hour.
- The days of *Per day, last 30 days* now also give how many quarters were estimated or missing, so a day is only marked when an hour or more is affected.
