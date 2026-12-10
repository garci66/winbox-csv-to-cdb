# csv_to_cdb

Import a list of MikroTik routers from a CSV file into a WinBox (v4 / beta) `.cdb` address book.

The binary `.cdb` encoding is based on [alireza-k7/winbox-wbx-to-cdb](https://github.com/alireza-k7/winbox-wbx-to-cdb), adapted so the group is stored in field 8. I also looked at the code from [dko-strd/winbox4-cdb-edito](https://github.com/dko-strd/winbox4-cdb-editor/tree/main)

## Requirements

- Python 3.8 or newer
- No extra packages (standard library only)

## Quick start

1. Create a CSV file, for example `routers.csv`:

   ```csv
   name,address,username,password,group
   Core-R1,10.0.0.1,admin,secret1,Core
   Branch-01,192.168.88.1:8291,admin,secret2,Branches
   ```

2. Run the script:

   ```
   python3 csv_to_cdb.py routers.csv
   ```

   This creates `routers.cdb` next to the CSV.

3. Open WinBox and import `routers.cdb` into the address book.

## CSV format

A header row is required. Column names are case-insensitive and can appear in any order.

| Field    | Required | Accepted header names                                         |
|----------|----------|---------------------------------------------------------------|
| Name     | no       | `name`, `node`, `node name`, `node_name`, `hostname`, `identity` |
| Address  | **yes**  | `address`, `host`, `ip`, `ip address`, `addr`                 |
| Username | **yes**  | `username`, `user`, `login`, `user name`                      |
| Password | no       | `password`, `pass`, `pwd`                                     |
| Group    | no       | `group`, `folder`                                             |
| Note     | no       | `note`, `notes`, `comment`, `description`                     |

Notes:

- **Delimiter** is auto-detected: comma, semicolon, tab or `|`.
- **Encoding** defaults to UTF-8. A BOM, which Excel adds when saving a CSV, is handled automatically.
- **Address** may include a port, e.g. `192.168.88.1:8291`. MAC addresses work too.
- **Blank lines** are skipped.
- **Name and note:** `.cdb` entries have no separate name field. The node name is stored as the entry's note, which is the label WinBox displays. If a `note` column is also present, the label becomes `name - note`.
- **Values** can be at most 255 bytes each.

## Options

```
python3 csv_to_cdb.py INPUT.csv [-o OUTPUT.cdb] [-d DELIMITER] [-e ENCODING] [--sort] [--split]
```

| Option              | Description                                                                 |
|---------------------|-----------------------------------------------------------------------------|
| `-o`, `--output`    | Output path. Default: input file name with a `.cdb` extension.              |
| `-d`, `--delimiter` | Force a delimiter, e.g. `-d ";"` or `-d tab`. Default: auto-detect.         |
| `-e`, `--encoding`  | CSV text encoding, e.g. `-e cp1252`. Default: `utf-8-sig`.                  |
| `--sort`            | Sort entries by group, then by name.                                        |
| `--split`           | If there are more than 255 entries, write `NAME_1.cdb`, `NAME_2.cdb`, and so on. |

### Examples

```
# Basic conversion
python3 csv_to_cdb.py routers.csv

# Custom output name, sorted by group
python3 csv_to_cdb.py routers.csv -o winbox-book.cdb --sort

# Semicolon CSV exported from Excel with a Windows encoding
python3 csv_to_cdb.py routers.csv -d ";" -e cp1252

# More than 255 routers
python3 csv_to_cdb.py big-list.csv --split
```

## Output

When the conversion succeeds, the script prints a short summary:

```
Created routers.cdb (2 entries)
Total entries: 2 | groups: 2 (Branches, Core)
```

If any rows have no password, it also prints a warning.

On error, such as a missing column, an empty address or more than 255 entries without `--split`, it prints `Error: ...` with the CSV line number where possible and exits with code 1.

## Limitations

- **255 entries per file:** each record's index is a single byte, so one `.cdb` file holds at most 255 entries. Use `--split` for larger lists.
- **Unofficial format:** it was reverse-engineered, so a future WinBox release could change it.

## Security

Passwords are stored **in plain text** inside both the CSV and the generated `.cdb` file. Keep both files private, and delete the CSV once the import is done.

## .cdb record layout (reference)

The file starts with the magic bytes `0d f0 1d c0`. Each entry follows as a record:

```
[4-byte LE length] "M2" 07 00 00 01 01 00 fe 09 [index byte]
  field 1  = address
  field 2  = username
  field 3  = password
  field 4  = note (node name)
  field 9  = empty, flag 0xFE
  field 8  = group
  field 12 = "<own>"
  field 11 = empty
```

Each field is encoded as `[2-byte LE id][flag][0x21][1-byte length][UTF-8 value]`.

## AI disclaimer

The code was written with Claude. But I couldnt find any similar tool and I think its quite handy!
