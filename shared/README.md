# Shared artwork

Original vector artwork for Fun. Every game can use these images offline. Use the root-relative URL directly in an image element. The game's own asset helper points to its private asset directory.

| Image | URL pattern | Example |
| --- | --- | --- |
| Card face | `/shared/cards/{suit}-{rank}.svg` | `/shared/cards/spades-a.svg` |
| Card back | `/shared/cards/back.svg` | `/shared/cards/back.svg` |
| Die | `/shared/dice/{1–6}.svg` | `/shared/dice/5.svg` |

Use lowercase suit names `hearts`, `diamonds`, `clubs`, `spades` and ranks `a`, `2` through `10`, `j`, `q`, `k`. Cards measure 180 × 252 and dice 100 × 100. Scale them proportionally.

<img src="cards/hearts-a.svg" width="100" alt="Ace of hearts"> <img src="cards/clubs-6.svg" width="100" alt="Six of clubs"> <img src="cards/spades-j.svg" width="100" alt="Jack of spades"> <img src="cards/diamonds-q.svg" width="100" alt="Queen of diamonds"> <img src="cards/clubs-k.svg" width="100" alt="King of clubs"> <img src="cards/back.svg" width="100" alt="Card back">

<img src="dice/1.svg" width="60" alt="1"> <img src="dice/2.svg" width="60" alt="2"> <img src="dice/3.svg" width="60" alt="3"> <img src="dice/4.svg" width="60" alt="4"> <img src="dice/5.svg" width="60" alt="5"> <img src="dice/6.svg" width="60" alt="6">

```js
const card = document.createElement("img");
card.src = "/shared/cards/hearts-a.svg";
card.alt = "Ace of hearts";
card.width = 90;
root.append(card);
```

Localize alt text in your game. Keep hidden cards in server-side state and send only visible information to each player.
