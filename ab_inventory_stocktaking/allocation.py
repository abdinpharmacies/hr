from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
import json


STEP = Decimal('0.000001')
TOLERANCE = STEP / 2


def number(value, nonnegative=False):
    if type(value) not in (int, float, Decimal):
        raise ValueError('Invalid quantity')
    try:
        result = Decimal(str(value))
        if (not result.is_finite() or abs(result) >= 2**31
                or result != result.quantize(STEP) or (nonnegative and result < 0)):
            raise ValueError('Invalid quantity')
    except InvalidOperation:
        raise ValueError('Invalid quantity') from None
    return result


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def allocate(difference, batches, shortages):
    remaining = number(difference)
    result = []
    rates = {batch['source']: Decimal(str(batch.get('rate', 1))) for batch in batches}

    def physical(reference, source, available=None):
        rate = rates[source]
        if not rate.is_finite() or rate <= 0:
            raise ValueError('Invalid conversion')
        if available is not None and abs(reference - available * rate) < TOLERANCE:
            return available
        quantity = (reference / rate).quantize(STEP, rounding=ROUND_HALF_UP)
        if available is not None:
            quantity = min(quantity, available)
        return number(quantity, nonnegative=True)

    if remaining < 0:
        for batch in sorted(batches, key=lambda row: (row['receipt'], row['source'])):
            available = max(number(batch['quantity']), Decimal(0))
            take = physical(-remaining, batch['source'], available)
            if take:
                result.append(dict(source=batch['source'], quantity=float(-take), recovery=False))
                remaining += take * rates[batch['source']]
            if abs(remaining) < TOLERANCE:
                break
    elif remaining > 0:
        eligible = {batch['source'] for batch in batches}
        for shortage in shortages:
            if shortage['source'] not in eligible:
                raise ValueError('Original recovery batch is not eligible')
            take = physical(remaining, shortage['source'], number(shortage['remaining'], nonnegative=True))
            if take:
                result.append(dict(source=shortage['source'], quantity=float(take), recovery=shortage['id']))
                remaining -= take * rates[shortage['source']]
            if abs(remaining) < TOLERANCE:
                break
        if remaining >= TOLERANCE and batches:
            batch = max(batches, key=lambda row: (row['receipt'], row['source']))
            quantity = physical(remaining, batch['source'])
            result.append(dict(source=batch['source'], quantity=float(quantity), recovery=False))
            remaining -= quantity * rates[batch['source']]
    if abs(remaining) >= TOLERANCE:
        raise ValueError('No verified eligible batch can absorb the difference')
    return result
