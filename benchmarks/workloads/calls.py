def transform(x):
    return x * 3 + 7

n = int(input())
i = 0
total = 0
while i < n:
    total = total + transform(i)
    i = i + 1
print(total)
