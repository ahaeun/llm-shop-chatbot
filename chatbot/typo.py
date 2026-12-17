"""
상품 이름의 오타를 코드로 찾기

글자를 소리대로 풀어서 비교한다. 모양은 달라도 소리가 같으면 같은 말로 본다.
    혈압계 → ㅎㅕㄹㅏㅂㄱㅔ
    혀랍계 → ㅎㅕㄹㅏㅂㄱㅔ   (같음)
    혈압약 → ㅎㅕㄹㅏㅂㅑㄱ   (다름. 오타가 아니라 다른 말)

한/영 키를 잘못 누른 것도 찾는다. 영어 자판의 같은 자리에 있는 한글로 바꿔 본다.
    gufdkqrP → 혈압계
"""

import re

FIRST = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
MIDDLE = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
LAST = ["", *"ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"]
SAME_VOWEL = str.maketrans("ㅐㅒㅖ", "ㅔㅔㅔ")              # 게, 계, 개는 소리가 비슷하다
SAME_LAST = str.maketrans("ㄲㅋㅅㅆㅈㅊㅌㅍ", "ㄱㄱㄷㄷㄷㄷㄷㅂ")  # 받침 ㅍ은 ㅂ으로 소리 난다 (무릎 → 무릅)


def sounds(word: str) -> str:
    """한글을 소리 단위로 푼다."""
    result = ""
    for char in word:
        code = ord(char) - ord("가")
        if not 0 <= code < 11172:  # 한글이 아니면 그대로 둔다
            result += char
            continue
        first, middle, last = FIRST[code // 588], MIDDLE[code % 588 // 28], LAST[code % 28]
        result += ("" if first == "ㅇ" else first) + middle.translate(SAME_VOWEL) + last.translate(SAME_LAST)
    return result


def one_letter_off(a: str, b: str) -> bool:
    """소리 하나만 바뀐 경우인지"""
    return len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1


def is_typo(word: str, name: str) -> bool:
    if word == name:
        return False
    if sounds(word) == sounds(name):
        return True
    # 네 글자 이상이면 소리 하나까지 틀려도 된다. 짧은 말은 다른 말일 수 있어 허용하지 않는다.
    # "마사지가"처럼 조사가 붙은 말을 오타로 보지 않도록 끝 글자는 같아야 한다
    return len(name) >= 4 and sounds(word[-1]) == sounds(name[-1]) and one_letter_off(sounds(word), sounds(name))


def find_typos(question: str, product_names: list) -> dict:
    """{잘못 쓴 말: 정확한 상품 이름}. 예: {"혀랍계": "가정용 혈압계"}"""
    tokens = question.split()
    candidates = tokens + [a + b for a, b in zip(tokens, tokens[1:])]  # "무릅 보호데"처럼 띄어 쓴 것도 본다
    found = {}
    for product in product_names:
        for name in {product.replace(" ", ""), product.split()[-1]}:   # "가정용혈압계", "혈압계"
            for candidate in candidates:
                word = candidate[:len(name)]                           # 뒤에 붙은 조사는 뺀다
                if len(word) == len(name) and is_typo(word, name):
                    found[word] = product
    return found


# ── 한/영 오타: 한글 자판으로 쳐야 할 것을 영어 상태로 친 경우 ────────
#    gufdkqrP → ㅎㅕㄹㅇㅏㅂㄱㅖ → 혈압계   (자판에서 같은 자리의 글자로 바꾼 뒤 합친다)
KEYS = dict(zip("qwertyuiopasdfghjklzxcvbnmQWERTOP",
                "ㅂㅈㄷㄱㅅㅛㅕㅑㅐㅔㅁㄴㅇㄹㅎㅗㅓㅏㅣㅋㅌㅊㅍㅠㅜㅡㅃㅉㄸㄲㅆㅒㅖ"))
TWO_VOWELS = {"ㅗㅏ": "ㅘ", "ㅗㅐ": "ㅙ", "ㅗㅣ": "ㅚ", "ㅜㅓ": "ㅝ", "ㅜㅔ": "ㅞ", "ㅜㅣ": "ㅟ", "ㅡㅣ": "ㅢ"}
TWO_LASTS = {"ㄱㅅ": "ㄳ", "ㄴㅈ": "ㄵ", "ㄴㅎ": "ㄶ", "ㄹㄱ": "ㄺ", "ㄹㅁ": "ㄻ", "ㄹㅂ": "ㄼ",
             "ㄹㅅ": "ㄽ", "ㄹㅌ": "ㄾ", "ㄹㅍ": "ㄿ", "ㄹㅎ": "ㅀ", "ㅂㅅ": "ㅄ"}


def join_letters(letters: str) -> str:
    """낱자를 글자로 합친다. ㅎㅕㄹㅇㅏㅂㄱㅖ → 혈압계. 합칠 수 없는 낱자는 그대로 둔다."""
    result, i = "", 0
    vowel_at = lambda k: k < len(letters) and letters[k] in MIDDLE
    while i < len(letters):
        if letters[i] not in FIRST or not vowel_at(i + 1):  # 글자의 시작은 자음 + 모음이어야 한다
            result += letters[i]
            i += 1
            continue
        first, middle = letters[i], letters[i + 1]
        i += 2
        if letters[i:i + 1] and middle + letters[i] in TWO_VOWELS:  # ㅗ + ㅏ → ㅘ
            middle = TWO_VOWELS[middle + letters[i]]
            i += 1
        last = ""
        # 다음 자음 뒤에 모음이 오면, 그 자음은 받침이 아니라 다음 글자의 첫소리다 (dkqrP: 압 + 계)
        if i < len(letters) and letters[i] in LAST and not vowel_at(i + 1):
            last = letters[i]
            i += 1
            if letters[i:i + 1] and last + letters[i] in TWO_LASTS and not vowel_at(i + 1):  # ㄹ + ㄱ → ㄺ
                last = TWO_LASTS[last + letters[i]]
                i += 1
        result += chr(ord("가") + (FIRST.index(first) * 21 + MIDDLE.index(middle)) * 28 + LAST.index(last))
    return result


def english_keys_to_hangul(word: str) -> str | None:
    """영어로 친 말을 한글로 바꾼다. 빠짐없이 완성된 글자가 되지 않으면 진짜 영어로 보고 None."""
    hangul = join_letters("".join(KEYS.get(c, KEYS.get(c.lower(), c)) for c in word))
    return hangul if all("가" <= c <= "힣" for c in hangul) else None


def fix_keyboard(question: str, product_names: list) -> str | None:
    """한/영 키를 잘못 누른 질문이면 한글로 바꾼 질문을, 아니면 None을 돌려준다.
    진짜 영어를 잘못 바꾸지 않도록 둘 중 하나일 때만 바꾼다.
      - 한글이 하나도 없고, 영어 글자 대부분이 한글로 바뀜     gufdkqrP djfakdpdy?  → 혈압계 얼마에요?
      - 바꾼 말이 상품 이름이거나 상품 이름의 오타             gufdkqrP 재고 있어요? → 혈압계 재고 있어요?"""
    words = re.findall(r"[A-Za-z]{2,}", question)  # 한 글자 영어(A100의 A)는 보지 않는다
    converted = {w: h for w in words if (h := english_keys_to_hangul(w))}
    if not converted:
        return None
    # 글자 수로 따진다. go, to 같은 짧은 영어는 우연히 한글(해, 새)이 되므로 단어 수로 세면 속는다
    share = sum(map(len, converted)) / sum(map(len, words))
    all_english = not re.search("[가-힣]", question) and share > 0.6
    names = {n for product in product_names for n in (product.replace(" ", ""), *product.split())}
    product_like = any(h[:len(n)] == n or find_typos(h, [n]) for h in converted.values() for n in names)
    if not (all_english or product_like):
        return None
    return re.sub(r"[A-Za-z]{2,}", lambda m: converted.get(m[0], m[0]), question)
