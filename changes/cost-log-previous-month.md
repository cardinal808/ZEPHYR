### On the first days of a month, the cost log of the month before is read too

Some lookups read back in the cost log: the forecast quality (how far past price forecasts were off, for the margin on forecast prices), the guess of a quarter from the same time on the last 7 days, and a price that is missing. They only looked in the current month, so on the 1st they had a few quarters left and the margin on forecast prices could jump until the month had a few days. They now read the month before as well, also after a restart. Quarters that get changed are still only those of the current month.
