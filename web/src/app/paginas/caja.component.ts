import { Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { filter } from 'rxjs';
import { PesosPipe } from '../compartido/pesos.pipe';
import { Cuenta, ResultadoPago } from '../modelos';
import { RestauranteService } from '../servicios/restaurante.service';

/** Caja: mesas ocupadas, cuenta de la mesa, cobro y boleta (o aviso de boleta pendiente). */
@Component({
  selector: 'app-caja',
  imports: [PesosPipe],
  templateUrl: './caja.component.html',
})
export class CajaComponent {
  protected readonly srv = inject(RestauranteService);

  protected readonly mesaSeleccionada = signal<number | null>(null);
  protected readonly cuenta = signal<Cuenta | null>(null);
  protected readonly pago = signal<ResultadoPago | null>(null);
  protected readonly cobrando = signal(false);
  protected readonly error = signal('');

  protected readonly mesasOcupadas = computed(() => this.srv.mesas().filter((m) => m.ocupada));
  /** La cuenta en pantalla es la de la mesa elegida: solo entonces se puede cobrar. */
  protected readonly cuentaVigente = computed(() => {
    const cuenta = this.cuenta();
    return cuenta !== null && cuenta.numeroMesa === this.mesaSeleccionada();
  });
  /** Pedidos de la mesa elegida que todavía no están listos (impiden el cobro). */
  protected readonly sinTerminar = computed(() =>
    this.srv.pedidos().filter((p) => p.numeroMesa === this.mesaSeleccionada() && p.estado !== 'Listo'));

  private consultaBoleta: ReturnType<typeof setInterval> | undefined;

  constructor() {
    // Si cambia un pedido de la mesa elegida, la cuenta se vuelve a pedir.
    this.srv.cambios
      .pipe(filter((p) => p.numeroMesa === this.mesaSeleccionada() && p.estado !== 'Pagado'),
            takeUntilDestroyed())
      .subscribe(() => void this.cargarCuenta());
    inject(DestroyRef).onDestroy(() => this.detenerConsultaBoleta());
  }

  protected async elegirMesa(numero: number): Promise<void> {
    this.mesaSeleccionada.set(numero);
    this.cuenta.set(null); // no mostrar la cuenta de la mesa anterior mientras carga la nueva
    this.pago.set(null);
    this.error.set('');
    this.detenerConsultaBoleta();
    await this.cargarCuenta();
  }

  private async cargarCuenta(): Promise<void> {
    const mesa = this.mesaSeleccionada();
    if (mesa === null) return;
    try {
      const cuenta = await this.srv.obtenerCuenta(mesa);
      // Si mientras tanto se eligió otra mesa, esta respuesta llegó atrasada: se ignora.
      if (mesa !== this.mesaSeleccionada()) return;
      this.cuenta.set(cuenta);
      this.error.set('');
    } catch (e) {
      if (mesa !== this.mesaSeleccionada()) return;
      this.cuenta.set(null);
      this.error.set((e as Error).message);
    }
  }

  protected async cobrar(): Promise<void> {
    const mesa = this.mesaSeleccionada();
    if (mesa === null || !this.cuentaVigente()) return;
    this.cobrando.set(true);
    this.error.set('');
    try {
      const resultado = await this.srv.cobrarMesa(mesa);
      this.pago.set(resultado);
      this.cuenta.set(null);
      if (resultado.boletaPendiente) this.iniciarConsultaBoleta(resultado.pagoId);
    } catch (e) {
      this.error.set((e as Error).message);
    } finally {
      this.cobrando.set(false);
    }
  }

  /** Boleta pendiente: se consulta cada cierto tiempo hasta que el servidor logre emitirla. */
  private iniciarConsultaBoleta(pagoId: number): void {
    this.detenerConsultaBoleta();
    this.consultaBoleta = setInterval(() => void this.consultarBoleta(pagoId), this.srv.reintentoMs);
  }

  protected async consultarBoleta(pagoId: number): Promise<void> {
    try {
      const texto = await this.srv.obtenerBoleta(pagoId);
      if (texto !== '') {
        this.pago.update((p) => (p ? { ...p, boletaPendiente: false, textoBoleta: texto } : p));
        this.detenerConsultaBoleta();
      }
    } catch {
      // Sin conexión: se vuelve a intentar en la próxima consulta.
    }
  }

  private detenerConsultaBoleta(): void {
    clearInterval(this.consultaBoleta);
    this.consultaBoleta = undefined;
  }
}
