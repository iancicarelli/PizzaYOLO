// Tipos que usan los componentes. Son objetos simples de TypeScript: los
// componentes no conocen los tipos generados por Ice (eso queda en
// RestauranteService).

export type EstadoPedido = 'Pendiente' | 'EnPreparacion' | 'Listo' | 'Pagado';

/** Texto para mostrar cada estado en pantalla. */
export const NOMBRE_ESTADO: Record<EstadoPedido, string> = {
  Pendiente: 'Pendiente',
  EnPreparacion: 'En preparación',
  Listo: 'Listo',
  Pagado: 'Pagado',
};

export interface Plato {
  id: number;
  nombre: string;
  precio: number;
}

export interface Mesa {
  numero: number;
  ocupada: boolean;
}

export interface Item {
  nombre: string;
  cantidad: number;
  precioUnitario: number;
}

export interface Pedido {
  id: number;
  numeroMesa: number;
  estado: EstadoPedido;
  detalle: Item[];
}

export interface ItemSolicitado {
  platoId: number;
  cantidad: number;
}

export interface Cuenta {
  numeroMesa: number;
  detalle: Item[];
  total: number;
}

export interface ResultadoPago {
  pagoId: number;
  total: number;
  boletaPendiente: boolean;
  textoBoleta: string;
}
