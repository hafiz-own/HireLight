# Lecture 7: B-trees

A B-tree of order m keeps every node except the root at least half full. Each internal
node with k keys has k + 1 children, and all leaves sit at the same depth, so search,
insert and delete take O(log n) time.

Insertion: find the leaf, insert the key in order; if the leaf overflows, split it at the
median and push the median up to the parent, splitting upwards as needed.

Deletion: remove the key; if a node underflows, borrow a key from a sibling or merge with
it, pulling a key down from the parent.

B-trees suit disks because one node fills one block, so few block reads are needed.
