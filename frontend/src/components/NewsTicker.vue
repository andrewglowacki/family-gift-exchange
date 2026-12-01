<script setup>
const HEADLINES = [
  "Rudolph's nose now visible from space; astronauts reach for sunglasses",
  "Local snowman reports feeling 'a little warm'; friends bring him ice cream",
  "Cookie consumption at all-time high; Santa's belt requests a holiday of its own",
  "Dasher and Dancer spotted doing the cha-cha; Prancer 'not surprised'",
  "Elf on the Shelf caught moving between shelves: 'It's not what it looks like'",
  "Partridge refuses to leave pear tree, citing 'excellent views'",
  "Twelve drummers and eleven pipers form surprisingly good band",
  "Frosty swaps corncob pipe for a candy cane; says it 'just tastes better'",
  "Sleigh GPS insists every house is 'the next one'",
  "Comet and Cupid in heated dispute over who gets the window seat",
  "Study finds most fruitcakes are the same fruitcake, re-gifted since 1962",
  "Chimney sweeps baffled by mysterious soot-covered boot prints",
  "Wise men's camels take 'the scenic route' for the third year running",
  "Little Drummer Boy releases album; neighbours request fewer pa-rum-pums",
  "Snow day declared at the North Pole, which is every day",
  "Ugly sweater sales soar; reindeer demand matching knitwear",
  "Polar bears deny all involvement in missing cookie incident",
  "Hot cocoa shortage averted after elves find secret marshmallow stash",
  "Mistletoe sightings up 40%; awkward moments up 400%",
  "Santa checks list twice, then a third time 'just to be safe'",
  "Mrs. Claus's gingerbread wins Best in Show for the 300th straight year",
  "Elves' annual snowball fight ends in a tie for the 500th year in a row",
  "Reindeer flight school graduates first class of 'mostly hovering' students",
  "Jingle bells confirmed to be jingling all the way, as long suspected",
  "North Pole forecast: snow, followed by more snow, then cocoa",
  "Sugar plum fairies say dancing in children's heads is 'very crowded this year'",
  "Toy workshop's rubber duck production reaches quack-tastic levels",
  "Penguins visiting the North Pole admit they are 'very, very lost'",
  "Christmas tree wins staring contest against cat; cat demands rematch",
  "Stockings hung by the chimney with care; one sock missing since 1987",
  "Sleigh bells upgraded to 'extra jingly'",
  "Grinch's heart grows three sizes; local tailor fully booked",
  "Carolers hit the high note; nearby icicles shatter in applause",
  "Elf sets record for tallest stack of wrapped presents: 'just one more'",
  "Abominable Snowman insists he's 'actually quite nice' once you get to know him",
  "Tinsel found in places tinsel has no business being",
  "Nutcracker successfully cracks nut; crowd goes wild",
  "Candy cane stripes confirmed to be hand-painted by very patient elves",
  "Santa's lap reports record number of 'I want a pony' requests",
  "Reindeer games postponed after Blitzen eats the scoreboard",
  "Gingerbread man spotted running; witnesses say 'you can't catch him'",
  "Snowflake declared 'one of a kind', just like all the others",
];

const shuffled = [...HEADLINES].sort(() => Math.random() - 0.5);
const duration = `${Math.round(shuffled.join("").length / 9)}s`;
</script>

<template>
  <div class="ticker" role="marquee" aria-label="North Pole News headlines">
    <div class="ticker-label">🗞️ NORTH POLE NEWS</div>
    <div class="ticker-track">
      <div class="ticker-items" :style="{ animationDuration: duration }">
        <!-- two copies so the loop is seamless -->
        <span v-for="n in 2" :key="n" :aria-hidden="n === 2">
          <span v-for="h in shuffled" :key="h" class="ticker-item">{{ h }}<span class="ticker-sep">❄</span></span>
        </span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ticker {
  display: flex;
  align-items: stretch;
  background: var(--xmas-green-dark);
  color: #fff;
  font-size: 0.9rem;
  border-bottom: 2px solid var(--xmas-gold);
  overflow: hidden;
  position: relative;
  z-index: 2;
}
.ticker-label {
  flex: none;
  background: var(--xmas-gold);
  color: #3a2600;
  font-weight: 800;
  padding: 0.35rem 0.8rem;
  letter-spacing: 0.04em;
  white-space: nowrap;
  box-shadow: 4px 0 8px rgba(0, 0, 0, 0.25);
  z-index: 1;
}
.ticker-track {
  overflow: hidden;
  flex: 1;
  display: flex;
  align-items: center;
}
.ticker-items {
  display: inline-flex;
  white-space: nowrap;
  animation: ticker linear infinite;
}
.ticker:hover .ticker-items {
  animation-play-state: paused;
}
.ticker-item {
  padding-left: 1rem;
}
.ticker-sep {
  padding-left: 1rem;
  color: var(--xmas-gold);
}
@keyframes ticker {
  from { transform: translateX(0); }
  to { transform: translateX(-50%); }
}
@media (prefers-reduced-motion: reduce) {
  .ticker-items { animation: none; }
  .ticker-track { overflow-x: auto; }
}
</style>
