import base64
import binascii
from io import BytesIO
from zipfile import BadZipFile, ZipFile

from openpyxl import load_workbook


def read_shortage_codes(payload, filename):
    if not filename or not filename.lower().endswith('.xlsx'):
        raise ValueError('Upload an Excel file in .xlsx format.')
    try:
        content = base64.b64decode(payload or b'', validate=True)
        if len(content) > 5 * 1024 * 1024:
            raise ValueError('The Excel file must not exceed 5 MB or 10000 product rows.')
        with ZipFile(BytesIO(content)) as archive:
            if sum(item.file_size for item in archive.infolist()) > 20 * 1024 * 1024:
                raise ValueError('The Excel file must not exceed 5 MB or 10000 product rows.')
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=False)
    except (binascii.Error, BadZipFile, OSError, KeyError) as error:
        raise ValueError('The Excel file could not be read.') from error
    try:
        rows = workbook.active.iter_rows()
        headers = next(rows, ())
        columns = [
            index for index, cell in enumerate(headers)
            if str(cell.value or '').strip().lower() in {'code', 'item code', 'كود الصنف'}
        ]
        if len(columns) != 1:
            raise ValueError('The first row must contain exactly one product code column.')
        codes = set()
        for index, row in enumerate(rows, start=1):
            if index > 10000:
                raise ValueError('The Excel file must not exceed 5 MB or 10000 product rows.')
            cell = row[columns[0]] if columns[0] < len(row) else None
            if cell is None or cell.value is None or cell.value == '':
                continue
            if cell.data_type in {'f', 'e', 'b'} or not isinstance(cell.value, (str, int, float)):
                raise ValueError('Product codes must be text or whole numbers, without formulas.')
            value = cell.value
            if isinstance(value, float):
                if not value.is_integer():
                    raise ValueError('Product codes must be text or whole numbers, without formulas.')
                value = int(value)
            codes.add(str(value).strip())
        codes.discard('')
        if not codes:
            raise ValueError('The Excel file contains no product codes.')
        return sorted(codes)
    finally:
        workbook.close()
