// The contract between GameScene.client.vue and one game's scene module (scene/mystery.ts, ...).
// A scene module builds geometry from the game's PUBLIC state only, marks what the player can pick, and
// updates highlights when the state or the local selection changes. It never calls the API.
import type { SceneEngine, EngineOptions } from './engine'
import type { Walker } from './walker'

export interface SceneInstance<State = any, Focus = any> {
  /** Called with every new public state and local selection. Must be cheap; it may be called often. */
  update(state: State, focus: Focus): void
  /** Free what the module created beyond the engine's tracker (usually nothing). */
  dispose(): void
  /** The player's walking character (Mansion, kitchen); GameScene feeds it WASD and E. */
  walker?: Walker
}

export interface SceneModule<State = any, Focus = any> {
  camera: EngineOptions['camera']
  background: number
  create(engine: SceneEngine, state: State, focus: Focus): SceneInstance<State, Focus>
}
