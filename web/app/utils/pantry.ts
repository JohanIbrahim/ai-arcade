// The pantry items the 3D kitchen can draw as props (and the quick-add buttons in both views). Typed ingredients
// are not limited to this list: anything else is drawn as a labelled jar. Kept out of scene/ so the page does
// not pull three.js into its own bundle.
export const PANTRY = ['tomato', 'egg', 'cheese', 'chicken', 'garlic', 'lemon', 'onion', 'carrot', 'potato',
  'mushroom', 'rice', 'pasta'] as const
