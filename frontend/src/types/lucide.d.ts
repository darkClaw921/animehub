/** Прямые пути к иконкам lucide-react не имеют типов, а барел-импорт тормозит сборку. */
declare module 'lucide-react/dist/esm/icons/*' {
  import type { ComponentType, SVGProps } from 'react'

  const Icon: ComponentType<
    SVGProps<SVGSVGElement> & {
      size?: number | string
      absoluteStrokeWidth?: boolean
    }
  >
  export default Icon
}
