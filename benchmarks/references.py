"""Independent closed-form correctness references, outside timed processes."""

def reference(kind, n):
    cycles, remainder = divmod(n, 97)
    modular_sum = cycles * (96 * 97 // 2) + remainder * (remainder - 1) // 2
    if kind == 'mod97':
        return modular_sum
    if kind == 'affine':
        return 3 * n * (n - 1) // 2 + 7 * n
    if kind == 'containers':
        return modular_sum + n
    raise ValueError('unknown correctness reference: ' + kind)
