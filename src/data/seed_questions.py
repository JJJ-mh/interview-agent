"""
种子面试题 — 手动编写的 10 道高质量面试题。

Week 1 用，后续爬虫来了再批量扩充。
每道题有: topic, difficulty, content, reference_answer, tags
"""

SEED_QUESTIONS = [
    # ── Python (4 题) ──
    {
        "topic": "Python",
        "difficulty": "medium",
        "source": "manual",
        "content": "请解释 Python 的 GIL（全局解释器锁）是什么？它为什么存在，以及它对多线程程序有什么影响？",
        "reference_answer": """GIL (Global Interpreter Lock) 是 CPython 中的互斥锁，确保同一时刻只有一个线程执行 Python 字节码。

存在原因：
- CPython 的内存管理（引用计数）不是线程安全的，GIL 是最简单的解决方案
- 避免引入细粒度锁带来的性能开销和死锁风险

影响：
- CPU 密集型多线程程序无法利用多核优势（实际串行执行）
- IO 密集型程序影响较小（IO 等待时会释放 GIL）
- 多进程（multiprocessing）可以绕过 GIL 限制

Python 3.13 引入了可选的无 GIL 模式，正在逐步改善。""",
        "tags": "Python,GIL,多线程,并发",
    },
    {
        "topic": "Python",
        "difficulty": "medium",
        "content": "Python 中的装饰器（decorator）是什么？请写一个简单的计时装饰器，并解释 @ 语法糖的工作原理。",
        "reference_answer": """装饰器是一个接受函数作为参数并返回新函数的可调用对象，用于在不修改原函数代码的情况下增加额外功能。

计时装饰器示例：
```python
import time
from functools import wraps

def timer(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        start = time.time()
        result = func(*args, **kwargs)
        print(f"{func.__name__} took {time.time()-start:.2f}s")
        return result
    return wrapper

@timer
def slow_function():
    time.sleep(1)
```

@ 语法糖原理：
- @timer 等价于 slow_function = timer(slow_function)
- 把原函数传给装饰器，用返回的新函数替换原函数
- functools.wraps 保留原函数的 __name__、__doc__ 等元信息""",
        "tags": "Python,装饰器,语法,面试高频",
    },
    {
        "topic": "Python",
        "difficulty": "easy",
        "content": "Python 中 list、tuple、set、dict 的区别是什么？各自的适用场景是什么？",
        "reference_answer": """| 类型 | 可变 | 有序 | 可重复 | 查找效率 | 场景 |
|------|------|------|--------|----------|------|
| list | 是 | 是 | 是 | O(n) | 有序集合，需要索引访问 |
| tuple | 否 | 是 | 是 | O(n) | 不可变数据，如函数多返回值 |
| set | 是 | 否 | 否 | O(1) | 去重、成员检查、交并差运算 |
| dict | 是 | 是* | key不可 | O(1) | 键值映射、缓存、计数 |

*Python 3.7+ dict 保持插入顺序。""",
        "tags": "Python,基础,数据结构",
    },
    {
        "topic": "Python",
        "difficulty": "hard",
        "content": "请解释 Python 的异步编程模型：async/await 的工作原理，事件循环（event loop）是什么？和回调、多线程相比有什么优势？",
        "reference_answer": """async/await 是 Python 的协程（coroutine）语法，基于事件循环实现协作式并发。

核心概念：
- async def 定义一个协程函数，调用它返回协程对象而非执行
- await 暂停当前协程，等待另一个协程完成，让出控制权给事件循环
- 事件循环是单线程调度器，管理所有协程的执行顺序

事件循环的工作：
1. 维护一个任务队列
2. 从队列取一个任务执行
3. 遇到 await 时暂停，注册回调，取下一个任务
4. IO 完成后唤醒暂停的协程

vs 回调：async/await 代码像同步代码一样直观，避免回调地狱
vs 多线程：无锁竞争、无上下文切换开销，适合 IO 密集型
vs 多进程：共享内存空间，通信成本低

限制：不适合 CPU 密集型任务（会阻塞事件循环），此时应用 run_in_executor
Python 的 asyncio 库还提供了 Task、Future、Queue 等高级抽象。""",
        "tags": "Python,异步,async,协程,事件循环",
    },

    # ── 系统设计 (3 题) ──
    {
        "topic": "系统设计",
        "difficulty": "medium",
        "content": "请设计一个短链接系统（类似 bit.ly）。需要考虑哪些方面？核心接口是什么？",
        "reference_answer": """短链接系统的设计要点：

1. 核心功能：
   - 长链接 → 短链接（编码）
   - 短链接 → 长链接（解码+重定向）

2. 算法选择：
   - Hash 方案：对长 URL 做 MD5/SHA1 → 取前7位 → Base62编码
     - 问题：哈希冲突需要处理
   - 自增 ID 方案：数据库自增ID → Base62编码
     - 简单，但需要分布式 ID 生成器（如 Snowflake）

3. 架构设计：
   - API 层：生成短链接、查询统计
   - 缓存层：Redis 缓存热门短链接映射（减少 DB 查询）
   - 存储层：MySQL（短链接-长链接映射表）
   - 重定向：301永久 or 302临时

4. 扩展考虑：
   - 分布式：一致性哈希分片
   - 限流：防止恶意生成短链接
   - 过期策略：冷数据归档

5. 额外功能：
   - 自定义短链接别名
   - 访问统计（点击次数、来源、地域）""",
        "tags": "系统设计,短链接,分布式,面试高频",
    },
    {
        "topic": "系统设计",
        "difficulty": "hard",
        "content": "请设计一个实时聊天系统（类似微信/WhatsApp）。核心要点包括：消息可靠性、实时性、群聊、离线消息。",
        "reference_answer": """实时聊天系统关键设计：

1. 通信协议：
   - WebSocket 长连接（实时性）
   - 或 HTTP 长轮询（兼容性好）

2. 消息可靠性（核心难点）：
   - 发送方 → 服务器（ACK 确认）
   - 服务器 → 接收方（ACK 确认）
   - 每条消息有唯一 seq_id，按序处理
   - 服务端持久化后才返回 ACK

3. 实时推送架构：
   - 连接服务（Gateway）：维护 WebSocket 连接
   - 消息服务：处理消息路由和存储
   - 用户在线状态：Redis 记录 user_id → gateway_node

4. 群聊设计：
   - 写扩散：发一条消息，写到每个群成员的收件箱（适合小群）
   - 读扩散：只写一条，每个成员拉取（适合大群）
   - 混合策略：小群写扩散，大群读扩散

5. 离线消息：
   - 用户离线时消息存服务端
   - 上线后从 last_seq_id 之后拉取

6. 数据存储：
   - 消息：HBase/Cassandra（时序数据，写多读少）
   - 关系/联系人：MySQL
   - 缓存：Redis（在线状态、最近消息）""",
        "tags": "系统设计,IM,WebSocket,消息,分布式",
    },
    {
        "topic": "系统设计",
        "difficulty": "easy",
        "content": "什么是负载均衡？常用的负载均衡算法有哪些？请至少说出 4 种并解释其优缺点。",
        "reference_answer": """负载均衡将请求分发到多个后端服务器，提高系统的可用性和吞吐量。

常用算法：

1. 轮询（Round Robin）：
   - 轮流分发请求
   - 优点：简单
   - 缺点：不考虑服务器负载差异

2. 加权轮询（Weighted Round Robin）：
   - 高性能服务器分配更多请求
   - 优点：适配异构集群
   - 缺点：权重需手动设置

3. 最少连接（Least Connections）：
   - 发给当前连接数最少的服务器
   - 优点：动态适应负载
   - 缺点：需要维护连接计数

4. IP 哈希（IP Hash）：
   - 对客户端 IP 哈希，同一 IP 总到同一服务器
   - 优点：会话保持（session sticky）
   - 缺点：服务器上下线会改变映射

5. 一致性哈希（Consistent Hash）：
   - 哈希环结构，服务器变更只影响相邻节点
   - 优点：扩缩容影响小
   - 缺点：实现复杂

层4（TCP）vs 层7（HTTP）负载均衡：
- L4：只看 IP+端口，性能高
- L7：能看 URL、Header、Cookie，路由更灵活""",
        "tags": "系统设计,负载均衡,基础",
    },

    # ── 算法 (2 题) ──
    {
        "topic": "算法",
        "difficulty": "medium",
        "content": "请实现 LRU（最近最少使用）缓存。要求 O(1) 时间复杂度的 get 和 put 操作。",
        "reference_answer": """LRU 缓存的核心是 哈希表 + 双向链表。

思路：
- 哈希表：O(1) 查找
- 双向链表：O(1) 移动节点到头部/删除尾部
- 每次访问，将节点移到链表头部
- 缓存满时，删除链表尾部节点

```python
class Node:
    def __init__(self, key=0, value=0):
        self.key = key
        self.value = value
        self.prev = None
        self.next = None

class LRUCache:
    def __init__(self, capacity: int):
        self.capacity = capacity
        self.cache = {}  # key → Node
        self.head = Node()  # 哨兵头
        self.tail = Node()  # 哨兵尾
        self.head.next = self.tail
        self.tail.prev = self.head

    def _remove(self, node):
        node.prev.next = node.next
        node.next.prev = node.prev

    def _add_to_head(self, node):
        node.next = self.head.next
        node.prev = self.head
        self.head.next.prev = node
        self.head.next = node

    def get(self, key):
        if key not in self.cache:
            return -1
        node = self.cache[key]
        self._remove(node)
        self._add_to_head(node)
        return node.value

    def put(self, key, value):
        if key in self.cache:
            self._remove(self.cache[key])
        node = Node(key, value)
        self.cache[key] = node
        self._add_to_head(node)
        if len(self.cache) > self.capacity:
            lru = self.tail.prev
            self._remove(lru)
            del self.cache[lru.key]
```

Python 标准库中可用 OrderedDict 或 @functools.lru_cache。""",
        "tags": "算法,LRU,链表,哈希表,面试高频",
    },
    {
        "topic": "算法",
        "difficulty": "easy",
        "content": "请解释什么是哈希表（Hash Table）？哈希冲突如何解决？请对比链地址法和开放地址法。",
        "reference_answer": """哈希表是通过哈希函数将键映射到数组索引的数据结构，实现 O(1) 平均查找。

哈希冲突解决方案：

1. 链地址法（Chaining）：
   - 每个槽维护一个链表/红黑树
   - 冲突时追加到链表
   - Java HashMap、Python dict（早期版本）使用
   - 优点：实现简单，删除方便
   - 缺点：额外内存开销，最坏 O(n)

2. 开放地址法（Open Addressing）：
   - 冲突时找下一个空槽
   - 线性探测：+1, +2, +3...
   - 二次探测：+1², +2², +3²...
   - 双重哈希：用第二个哈希函数决定步长
   - Python dict（3.6+）使用改进版开放地址法
   - 优点：缓存友好，内存紧凑
   - 缺点：删除困难（需惰性删除标记），装填因子受限

负载因子（load factor）= 元素数 / 容量
- 超过阈值（通常 0.75）时扩容 + rehash""",
        "tags": "算法,哈希表,基础,面试高频",
    },

    # ── 行为面试 (1 题) ──
    {
        "topic": "行为面试",
        "difficulty": "medium",
        "content": "请描述一次你在项目中遇到重大技术困难的经历。问题是什么？你是如何分析和解决的？最终结果如何？",
        "reference_answer": """这是一道经典行为面试题（STAR 方法回答）：

好的回答结构：
- S (Situation)：项目背景，遇到什么问题
- T (Task)：你需要完成什么
- A (Action)：你具体做了什么（分析、尝试、决策）
- R (Result)：结果如何，学到了什么

评分标准（面试官看什么）：
1. 问题的复杂度是否够（不是 trivial bug）
2. 分析方法是否系统（排查步骤、定位思路）
3. 是否有多种方案的对比和选择
4. 沟通和协作（是否求助、是否影响 deadline）
5. 总结和反思（学到了什么，下次怎么做更好）

常见踩坑：只说问题多大不说是怎么解决的；把团队的成果说成自己的；没有总结反思。""",
        "tags": "行为面试,STAR,软技能,通用",
    },
]


def insert_all() -> int:
    """将所有种子题插入数据库，返回插入数量。"""
    from src.data.database import insert_question

    count = 0
    for q in SEED_QUESTIONS:
        q.setdefault("source", "manual")
        q.setdefault("source_url", "")
        q.setdefault("source_id", "")
        q.setdefault("scraped_at", "")
        q.setdefault("is_active", 1)
        insert_question(q)
        count += 1
    print(f"Inserted {count} seed questions")
    return count


if __name__ == "__main__":
    from src.data.database import init_db
    init_db()
    insert_all()
