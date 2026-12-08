// Sort object references so swaps are visible to the object RC tracer.
function bubbleSort(items) {
    for (let end = items.length - 1; end > 0; --end) {
        let swapped = false;
        for (let i = 0; i < end; ++i) {
            const left = items[i], right = items[i + 1];
            if (left.key > right.key) {
                items[i] = right;
                items[i + 1] = left;
                swapped = true;
            }
        }
        if (!swapped) break;
    }
}

function check(keys, expectedOrder) {
    const items = keys.map((key, index) => ({ key, index }));
    bubbleSort(items);
    // Compare original indices too: equal keys must retain their order.
    if (items.map(item => item.index).join(',') !== expectedOrder.join(','))
        throw new Error('unexpected order for [' + keys + ']');
    return items.map(item => item.key);
}

const result = check([5, -1, 3, 3, 0], [1, 4, 2, 3, 0]);
check([], []);
check([7], [0]);
check([1, 2, 3], [0, 1, 2]);
check([3, 2, 1], [2, 1, 0]);
console.log('PASS: 5 cases; [5,-1,3,3,0] -> [' + result + ']');
