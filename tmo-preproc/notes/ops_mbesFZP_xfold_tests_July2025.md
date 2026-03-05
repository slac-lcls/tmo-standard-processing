Was running into memory issues when including the 'folds' features for cross validation.

Seems to be running just by removing the other detectors, want to check with a combination of stuff, reading 100 thousand events:


Job ID	Nodes	Tasks	Run Time	Status	Memory usage instatiating
9319889	3	24	00:06:43	0:0 	69%
9320493	3	48	Hangs	Hangs	100%
9320793	3	93	00:02:24	Fails	100%
9321341	4	32	00:03:37	Success	68%
9322107	4	64	00:01:26	Fails	100%
9322722	5	40	00:03:42	0:0	67%

Seems we want more nodes, and less tasks per node, which makes sense because we will fill up to quickly if the resources are allocated 480 GB per node …

But the question is, is can we make this scale to a better speed. Probably want to look at more data for this scenario, because most of the time will be used in building the accumulators rather than reading the actual data …

