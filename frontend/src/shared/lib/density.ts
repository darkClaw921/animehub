/**
 * Плотность интерфейса выставляет public/density.js — до монтирования React и до первой
 * отрисовки. Меняется она только вместе с перезагрузкой страницы (переключатель пишет
 * localStorage и перезагружает), поэтому значение читается один раз, без подписки.
 */
export function isTvDensity(): boolean {
  return document.documentElement.getAttribute('data-density') === 'tv'
}

/** Коды кнопок пультов. В event.key у них нет имён, поэтому только keyCode — он
 *  устаревший, но другого способа отличить «Назад» на WebOS от Tizen не существует. */
export const TV_KEY = {
  backWebOs: 461,
  backTizen: 10009,
  playPause: 415,
  pause: 19,
  playPauseTizen: 10252,
  fastForward: 417,
  rewind: 412,
} as const
