n = int(input())
items = []
i = 0
item = None
total = 0
while i < n:
    items.append({"id": i, "value": i % 97})
    i = i + 1
i = 0
while i < n:
    item = items[i]
    item["value"] = item["value"] + 1
    total = total + item["value"]
    i = i + 1
print(total)
