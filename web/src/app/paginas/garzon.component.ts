import { Component, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { filter } from 'rxjs';
import { PesosPipe } from '../compartido/pesos.pipe';
import { NOMBRE_ESTADO, Pedido, Plato } from '../modelos';
import { RestauranteService } from '../servicios/restaurante.service';

interface LineaBorrador {
  plato: Plato;
  cantidad: number;
}

/** Garzón: elegir mesa, armar el pedido desde el menú, enviarlo y recibir avisos de pedidos listos. */
@Component({
  selector: 'app-garzon',
  imports: [PesosPipe],
  templateUrl: './garzon.component.html',
})
export class GarzonComponent {
  protected readonly srv = inject(RestauranteService);
  protected readonly nombreEstado = NOMBRE_ESTADO;

  protected readonly mesaSeleccionada = signal<number | null>(null);
  protected readonly borrador = signal<LineaBorrador[]>([]);
  protected readonly enviando = signal(false);
  protected readonly error = signal('');
  protected readonly exito = signal('');
  /** Avisos de pedidos que pasaron a "Listo" mientras esta pantalla estaba abierta. */
  protected readonly avisos = signal<Pedido[]>([]);

  // Identifica un pedido con su mesa y sus platos exactos. Se conserva si se
  // reenvía el mismo borrador (el servidor reconoce el pedido y no lo duplica)
  // y se renueva cuando el borrador cambia: así un reenvío nunca devuelve un
  // pedido de otra mesa o con otros platos.
  private solicitudId = this.srv.nuevaSolicitudId();

  protected readonly total = computed(() =>
    this.borrador().reduce((suma, l) => suma + l.cantidad * l.plato.precio, 0));

  protected readonly pedidosDeMesa = computed(() =>
    this.srv.pedidos().filter((p) => p.numeroMesa === this.mesaSeleccionada()));

  constructor() {
    this.srv.cambios
      .pipe(filter((p) => p.estado === 'Listo'), takeUntilDestroyed())
      .subscribe((p) => this.avisos.update((lista) => [p, ...lista]));
  }

  protected elegirMesa(numero: number): void {
    if (numero !== this.mesaSeleccionada()) {
      this.mesaSeleccionada.set(numero);
      this.solicitudId = this.srv.nuevaSolicitudId();
    }
    this.exito.set('');
  }

  protected agregar(plato: Plato): void {
    this.cambiarCantidad(plato, +1);
  }

  protected cambiarCantidad(plato: Plato, delta: number): void {
    this.solicitudId = this.srv.nuevaSolicitudId();
    this.borrador.update((lineas) => {
      const existente = lineas.find((l) => l.plato.id === plato.id);
      if (!existente) return delta > 0 ? [...lineas, { plato, cantidad: delta }] : lineas;
      return lineas
        .map((l) => (l === existente ? { ...l, cantidad: l.cantidad + delta } : l))
        .filter((l) => l.cantidad > 0);
    });
  }

  protected async enviar(): Promise<void> {
    const mesa = this.mesaSeleccionada();
    if (mesa === null) return;
    this.enviando.set(true);
    this.error.set('');
    try {
      const items = this.borrador().map((l) => ({ platoId: l.plato.id, cantidad: l.cantidad }));
      const pedido = await this.srv.crearPedido(mesa, items, this.solicitudId);
      this.exito.set(`Pedido ${pedido.id} enviado a cocina (mesa ${pedido.numeroMesa}).`);
      this.borrador.set([]);
      this.solicitudId = this.srv.nuevaSolicitudId();
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.enviando.set(false);
    }
  }

  protected descartarAviso(pedido: Pedido): void {
    this.avisos.update((lista) => lista.filter((p) => p !== pedido));
  }
}
