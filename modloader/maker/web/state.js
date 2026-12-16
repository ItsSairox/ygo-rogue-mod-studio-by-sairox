// What every page shares: the schema, the open mod and everything it can name.
import { get } from './api.js';
export const state = { schema: null, summary: null, catalog: null, cardById: new Map(), cardByName: new Map(), archetypeNames: [] };

export async function loadCatalog() {
  const c = await get('catalog');
  state.catalog = c;
  state.cardById = new Map(c.cards.map(x => [x[0], x]));
  state.cardByName = new Map(c.cards.map(x => [x[1], x]));
  state.archetypeNames = [...new Set(c.cards.flatMap(x => x[9]))].sort((a, b) => a.localeCompare(b));
  return c;
}
