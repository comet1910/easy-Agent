######-有问题的代码-###############
# def mean(nums: list[float]) -> float:
#     return sum(nums) / len(nums)


# def median(nums: list[float]) -> float:
#     if not nums:
#         raise ValueError("nums cannot be empty")
#     s = sorted(nums)
#     mid = len(s) // 2
#     # Bug: 偶数长度时只取了右中位数，没有取中间两数的平均值
#     return float(s[mid])


def mean(nums: list[float]) -> float:
    if not nums:
        raise ValueError("nums cannot be empty")
    return sum(nums) / len(nums)


def median(nums: list[float]) -> float:
    if not nums:
        raise ValueError("nums cannot be empty")
    s = sorted(nums)
    mid = len(s) // 2
    if len(s) % 2 == 0:
        return (s[mid - 1] + s[mid]) / 2.0
    return float(s[mid])