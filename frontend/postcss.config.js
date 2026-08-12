import autoprefixer from 'autoprefixer'
import tailwindcss from 'tailwindcss'

import pxToRem from './postcss/px-to-rem.js'

// Плагины перечислены массивом, а не объектом: порядок здесь значим — px→rem обязан
// видеть уже развёрнутые утилиты Tailwind, иначе произвольные значения из разметки
// (h-[164px] и подобные) останутся в пикселях.
export default {
  plugins: [tailwindcss(), pxToRem(), autoprefixer()],
}
