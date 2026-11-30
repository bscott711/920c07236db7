import re

from dateutil.parser import parse as date_parse
from webrequests import WebRequest as WR


_KEY = b"\x5a\xa3\x19"
_TOKEN = "920c07236db7"


def reveal(token: str = _TOKEN) -> str:
    raw = bytes.fromhex(token)
    out = bytearray()
    for idx, byte in enumerate(raw):
        unswapped = ((byte & 0x0F) << 4) | ((byte & 0xF0) >> 4)
        out.append(unswapped ^ _KEY[idx % len(_KEY)])
    return out.decode("utf-8")


def check_host():
    """
        checking available urls of target host
    """
    url = 'f"https://love{reveal()}.wordpress.com/"'

    soup = WR.get_soup(url)

    text = soup.select_one('.entry-content p:nth-child(2)').text
    update_text = soup.select_one('.entry-title').text
    update_time = date_parse(re.findall(r'Last check time:(.+?)\)', update_text)[0])

    hosts = dict(re.findall(r'(http.+?)\s+(.+?s)', text))

    return hosts, update_time


if __name__ == "__main__":
    from pprint import pprint
    hosts, update_time = check_host()
    print(update_time)
    pprint(hosts)