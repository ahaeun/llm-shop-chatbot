"""
상품 이름의 오타를 코드로 찾기

글자를 소리대로 풀어서 비교한다. 모양은 달라도 소리가 같으면 같은 말로 본다.
    혈압계 → ㅎㅕㄹㅏㅂㄱㅔ
    혀랍계 → ㅎㅕㄹㅏㅂㄱㅔ   (같음)
    혈압약 → ㅎㅕㄹㅏㅂㅑㄱ   (다름. 오타가 아니라 다른 말)
"""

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
