i = 0
total = 0
while i < 100000:
    total = total + i % 97
    i = i + 1
print(total)
