# Навыки разработчика: алгоритмы и структуры данных

Категория: разработка · алгоритмы, сложность, структуры данных

## Сложности: шпаргалка

| Структура | Поиск | Вставка | Удаление |
|---|---|---|---|
| Массив | O(n) | O(n) | O(n) |
| Связный список | O(n) | O(1) | O(1) |
| Хэш-таблица | O(1)* | O(1)* | O(1)* |
| Дерево поиска (сбаланс.) | O(log n) | O(log n) | O(log n) |
| Куча | O(n) | O(log n) | O(log n) |
| Префиксное дерево | O(m) | O(m) | O(m) |

\* средний случай; худший O(n) при коллизиях.

| Сортировка | Среднее | Худшее | Память | Стабильность |
|---|---|---|---|---|
| Быстрая | O(n log n) | O(n²) | O(log n) | нет |
| Слиянием | O(n log n) | O(n log n) | O(n) | да |
| Пирамидная | O(n log n) | O(n log n) | O(1) | нет |
| Timsort (Python) | O(n log n) | O(n log n) | O(n) | да |

## Поиск

```python
def binary_search(arr, target):
    lo, hi = 0, len(arr) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if arr[mid] == target:
            return mid
        if arr[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1
```

Бинарный поиск работает только на **отсортированном** массиве.
Для «первой позиции, где условие истинно» — `bisect_left/right` из stdlib.

## Два указателя и скользящее окно

```python
def two_sum_sorted(arr, target):
    lo, hi = 0, len(arr) - 1
    while lo < hi:
        s = arr[lo] + arr[hi]
        if s == target: return (lo, hi)
        if s < target: lo += 1
        else: hi -= 1
    return None

def longest_unique_substring(s: str) -> int:
    seen, left, best = {}, 0, 0
    for right, ch in enumerate(s):
        if ch in seen and seen[ch] >= left:
            left = seen[ch] + 1
        seen[ch] = right
        best = max(best, right - left + 1)
    return best
```

## Динамическое программирование

```python
# рюкзак 0/1: O(n·W)
def knapsack(weights, values, W):
    dp = [0] * (W + 1)
    for w, v in zip(weights, values):
        for cap in range(W, w - 1, -1):
            dp[cap] = max(dp[cap], dp[cap - w] + v)
    return dp[W]

# LIS за O(n log n)
from bisect import bisect_left

def lis(nums):
    tails = []
    for x in nums:
        i = bisect_left(tails, x)
        if i == len(tails): tails.append(x)
        else: tails[i] = x
    return len(tails)

# редактирование (Левенштейн)
def edit_distance(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]
```

Признак DP: **перекрывающиеся подзадачи** + **оптимальная подструктура**.
Сначала напиши рекурсию с мемоизацией (`@lru_cache`), потом оптимизируй в таблицу.

## Графы

```python
from collections import deque

def bfs(graph, start):
    dist = {start: 0}
    q = deque([start])
    while q:
        v = q.popleft()
        for u in graph[v]:
            if u not in dist:
                dist[u] = dist[v] + 1
                q.append(u)
    return dist

def dijkstra(graph, start):           # graph[v] = [(u, weight)]
    import heapq
    dist = {start: 0}
    pq = [(0, start)]
    while pq:
        d, v = heapq.heappop(pq)
        if d > dist.get(v, float("inf")):
            continue
        for u, w in graph[v]:
            nd = d + w
            if nd < dist.get(u, float("inf")):
                dist[u] = nd
                heapq.heappush(pq, (nd, u))
    return dist
```

| Алгоритм | Когда |
|---|---|
| BFS | кратчайший путь без весов |
| DFS | циклы, топологическая сортировка |
| Dijkstra | веса ≥ 0 |
| Bellman-Ford | отрицательные веса |
| Floyd-Warshall | все пары, n ≤ 500 |
| Union-Find | компоненты связности, Kruskal |

## Структуры данных с нуля

```python
class LRUCache:
    def __init__(self, cap):
        from collections import OrderedDict
        self.cap, self.d = cap, OrderedDict()

    def get(self, k):
        if k not in self.d:
            return None
        self.d.move_to_end(k)
        return self.d[k]

    def put(self, k, v):
        self.d[k] = v
        self.d.move_to_end(k)
        if len(self.d) > self.cap:
            self.d.popitem(last=False)
```

## Производительность на практике

1. Правильная структура данных важнее микрооптимизаций:
   `set` вместо `list` для проверки вхождения (O(1) vs O(n)).
2. Избегай квадратичных алгоритмов в циклах (`in` по списку).
3. Кэшируй результаты (`lru_cache`) для чистых функций.
4. Используй встроенные функции (написаны на C): `sum`, `sorted`, `min`.
5. Профилируй перед оптимизацией (`cProfile`, `py-spy`).

## Задачи для тренировки

- Two Sum, 3Sum, Container With Most Water
- Valid Parentheses, Longest Valid Parentheses
- Merge Intervals, Insert Interval
- LRU Cache, Min Stack
- Binary Tree: max depth, level order, LCA
- Graph: number of islands, course schedule
- DP: coin change, longest increasing subsequence, edit distance
