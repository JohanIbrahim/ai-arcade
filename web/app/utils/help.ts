// How to play each game: drawn on the game's own board, notebook or screen at the start and on Help (Decision 129).
// Plain text only, so the screen-reader mirror reads it as is.
export const HELP: Record<'mystery' | 'kitchen' | 'quiz', string[]> = {
  mystery: [
    'Walk with W A S D; press E near someone or something to use it (or click it). F switches the flashlight on and off.',
    'Question a suspect: the notebook on the desk opens on the Interview page. Type, then Enter. You have a limited number of questions.',
    'Search rooms for clues; consult the case files at the desk. Everything you find is written in this notebook.',
    'Present Evidence: pick one of your clues and a recorded statement. A real contradiction forces an admission; an irrelevant one costs a strike; an inconclusive one costs nothing.',
    'Accuse at the evidence board: pick a suspect and a weapon, then confirm. A wrong accusation costs a strike. Three strikes and the killer escapes.',
    'Running out of questions never stops you presenting evidence or accusing. Escape leaves a page; Reset camera shows the whole house.',
  ],
  kitchen: [
    'Walk your chef with W A S D and press E at the fridge, the chalkboard or the prep counter (or click them).',
    'Each round has a theme and 60 seconds, counted by the kitchen. The timer starts when the kitchen is ready.',
    'At the open fridge, click food to put it in the basket; click a basket item to take it out. The basket is saved as you go.',
    'Serve at the prep counter before time is up, or the basket is sent for you when the timer ends. An empty basket ends the round.',
    'Your allergies always win over the theme. The judge scores the dish out of 10 on the star board.',
  ],
  quiz: [
    'Pick a topic on the main screen to start. Every question has 30 seconds, counted by the server.',
    'Answer on your podium screen (click, or press 1-4). The host reveals, then the next question starts.',
    'The last question is the Final Wager: in 15 seconds bet 0 up to all your points. Right adds the bet, wrong takes it away.',
    'Bets stay hidden until everyone locks. A missing bet counts as 0. The scoreboard shows the final standings.',
  ],
}
