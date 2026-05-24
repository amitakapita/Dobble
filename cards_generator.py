def get_combinations(n):
    return n*n -n + 1

def generate_cards(n: int) -> list:
    k = n - 1
    cards = []

    first_card = []
    for i in range(n):
        first_card.append(i + 1)
    cards.append(first_card)

    for i in range(k):
        card = [1]
        for j in range(k):
            card.append((k + 1) + i * k + (j + 1))
        cards.append(card)

    for i in range(k):
        for j in range(k):
            card = [i + 2]
            for m in range(k):
                val = (k + 1 + k * m + (i * m + j) % k + 1)
                card.append(val)
            cards.append(card)

    print(len(cards))
    for card in cards:
        print(card)

generate_cards(8)


cards2 = []
