n = int(input())
i = 0
total = 0
while i < n:
    total = total + i % 97
    i = i + 1
print(total)
