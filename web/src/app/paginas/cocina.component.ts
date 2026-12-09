import { Component, computed, inject, signal } from '@angular/core';
import { EstadoPedido, NOMBRE_ESTADO, Pedido } from '../modelos';
import { RestauranteService } from '../servicios/restaurante.service';

/** Columnas de la cocina y la acción que lleva al estado siguiente. */
const COLUMNAS: { estado: EstadoPedido; accion?: { texto: string; siguiente: EstadoPedido } }[] = [
  { estado: 'Pendiente', accion: { texto: 'Iniciar preparación', siguiente: 'EnPreparacion' } },
  { estado: 'EnPreparacion', accion: { texto: 'Marcar listo', siguiente: 'Listo' } },
  { estado: 'Listo' }, // de aquí solo sale al cobrar la mesa
];

/** Cocina: pedidos en tres columnas según su estado. Se actualiza sola con los callbacks. */
@Component({
  selector: 'app-cocina',
  template: `
    @if (error()) {
      <div class="alert alert-danger alert-dismissible" role="alert">
        {{ error() }}
        <button type="button" class="btn-close" aria-label="Cerrar" (click)="error.set('')"></button>
      </div>
    }
    <div class="row g-3">
      @for (col of columnas(); track col.estado) {
        <section class="col-md-4" [attr.data-columna]="col.estado">
          <h2 class="h5">{{ nombreEstado[col.estado] }} <span class="badge text-bg-secondary">{{ col.pedidos.length }}</span></h2>
          @for (p of col.pedidos; track p.id) {
            <div class="card mb-2 pedido" [attr.data-pedido]="p.id">
              <div class="card-header d-flex justify-content-between">
                <strong>Pedido {{ p.id }}</strong><span>Mesa {{ p.numeroMesa }}</span>
              </div>
              <ul class="list-group list-group-flush">
                @for (i of p.detalle; track $index) {
                  <li class="list-group-item">{{ i.cantidad }} × {{ i.nombre }}</li>
                }
              </ul>
              @if (col.accion; as accion) {
                <div class="card-body">
                  <button type="button" class="btn btn-sm btn-primary avanzar"
                          [disabled]="ocupado() === p.id || !srv.conectado()"
                          (click)="avanzar(p, accion.siguiente)">{{ accion.texto }}</button>
                </div>
              }
            </div>
          } @empty {
            <p class="text-body-secondary">Sin pedidos.</p>
          }
        </section>
      }
    </div>
  `,
})
export class CocinaComponent {
  protected readonly srv = inject(RestauranteService);
  protected readonly nombreEstado = NOMBRE_ESTADO;
  protected readonly error = signal('');
  /** Pedido cuyo cambio de estado se está enviando (evita doble clic). */
  protected readonly ocupado = signal<number | null>(null);

  protected readonly columnas = computed(() =>
    COLUMNAS.map((c) => ({ ...c, pedidos: this.srv.pedidos().filter((p) => p.estado === c.estado) })));

  protected async avanzar(pedido: Pedido, siguiente: EstadoPedido): Promise<void> {
    this.ocupado.set(pedido.id);
    this.error.set('');
    try {
      // No se modifica la lista aquí: el cambio llega por el callback del servidor.
      await this.srv.cambiarEstado(pedido.id, siguiente);
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.ocupado.set(null);
    }
  }
}
