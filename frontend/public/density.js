/**
 * Выставляет плотность интерфейса до первой отрисовки.
 *
 * Почему отдельным файлом, а не инлайном в index.html: CSP приложения — script-src 'self'
 * без 'unsafe-inline' и без nonce (backend/app/security/headers.py), поэтому встроенный
 * скрипт молча блокируется. Ослаблять CSP ради переключателя плотности незачем, а
 * собственный файл с того же origin ей полностью соответствует.
 *
 * Почему не в main.tsx: модульный граф грузится позже стилей, и ТВ-зритель успел бы
 * увидеть десктопную вёрстку с текстом 13px, после чего страницу перекорёжил бы reflow.
 * Обычный блокирующий <script> в <head> выполняется раньше отрисовки body.
 *
 * Источник истины — localStorage; ?tv=1 и ?tv=0 его перезаписывают и побеждают всегда.
 */
;(function () {
  var el = document.documentElement
  var search = location.search
  var forced = /[?&]tv=([01])/.exec(search)

  // Флаг из адреса обрабатывается первым и не зависит от localStorage: в приватном режиме
  // обращение к хранилищу бросает исключение, и раньше оно уносило с собой всю логику.
  if (forced) {
    if (forced[1] === '1') el.setAttribute('data-density', 'tv')
    try {
      localStorage.setItem('ah_density', forced[1] === '1' ? 'tv' : 'desktop')
    } catch (e) {
      /* приватный режим: решение не запомнится, но текущий заход отработает */
    }
    return
  }

  var saved = null
  try {
    saved = localStorage.getItem('ah_density')
  } catch (e) {
    /* хранилище недоступно — остаёмся на эвристике */
  }

  if (saved === 'desktop') return
  if (saved === 'tv') {
    el.setAttribute('data-density', 'tv')
    return
  }

  // Само включается только по однозначным маркерам: ложное срабатывание на 4K-мониторе
  // раздражает, а если зритель не найдёт переключатель, положение безвыходное.
  // Android TV и Google TV сюда намеренно не входят — их UA часто не отличим от обычного
  // Android, поэтому там показывается предложение включить режим (см. TvPrompt).
  if (/web0?s|tizen|smart-?tv|netcast|hbbtv|vidaa|aft[bmskt]|crkey/i.test(navigator.userAgent)) {
    el.setAttribute('data-density', 'tv')
  }
})()
