/**
 * Único lugar del front que usa Ice. Los componentes solo ven señales con el
 * estado (menú, mesas, pedidos, conexión) y métodos que devuelven promesas.
 *
 * Funcionamiento:
 * - Se conecta al servidor Python por WebSocket (host de la página + puerto de la configuración).
 * - Registra un objeto Observador en un adaptador sin endpoints y lo asocia a esa
 *   misma conexión (conexión bidireccional): el servidor llama a
 *   pedidoActualizado por ella, porque el navegador no puede aceptar conexiones.
 * - Si la conexión se cae, marca "Desconectado" y reintenta cada Web.ReintentoMs.
 *   Al reconectar vuelve a suscribirse y recarga todo el estado.
 */
import { Injectable, computed, signal } from '@angular/core';
import { Observable, Subject } from 'rxjs';
import type { Ice } from 'ice';
import type { Restaurante } from '../../generado/Restaurante';
import { Cuenta, EstadoPedido, Item, ItemSolicitado, Mesa, Pedido, Plato, ResultadoPago } from '../modelos';

// La biblioteca Ice para navegador y el código generado se cargan como scripts
// globales (angular.json -> "scripts"). Aquí solo se importan sus tipos.
const IceRt = (globalThis as any).Ice as typeof Ice;
const R = (globalThis as any).Restaurante as typeof Restaurante;

/** Servant del callback: Ice lo invoca cuando el servidor avisa un cambio. */
class ObservadorI extends R.Observador {
  constructor(private readonly alRecibir: (p: Restaurante.Pedido) => void) {
    super();
  }

  override pedidoActualizado(p: Restaurante.Pedido): void {
    this.alRecibir(p);
  }
}

@Injectable({ providedIn: 'root' })
export class RestauranteService {
  private readonly _conectado = signal(false);
  private readonly _menu = signal<Plato[]>([]);
  private readonly _numerosMesa = signal<number[]>([]);
  private readonly _pedidos = signal<Map<number, Pedido>>(new Map());
  private readonly _cambios = new Subject<Pedido>();

  /** true mientras haya conexión y suscripción activas con el servidor. */
  readonly conectado = this._conectado.asReadonly();
  readonly menu = this._menu.asReadonly();
  /** Pedidos no pagados, ordenados por número. */
  readonly pedidos = computed(() => [...this._pedidos().values()].sort((a, b) => a.id - b.id));
  /**
   * Mesas con su ocupación. Se calcula con la misma lista de pedidos que muestran
   * las pantallas (regla del servidor: ocupada = tiene pedidos sin pagar), así la
   * marca "ocupada" nunca contradice los pedidos visibles, aunque una respuesta se atrase.
   */
  readonly mesas = computed<Mesa[]>(() => {
    const ocupadas = new Set(this.pedidos().map((p) => p.numeroMesa));
    return this._numerosMesa().map((numero) => ({ numero, ocupada: ocupadas.has(numero) }));
  });
  /** Cada pedido que el servidor avisa que cambió. */
  readonly cambios: Observable<Pedido> = this._cambios.asObservable();

  private comunicador!: Ice.Communicator;
  private servicio!: Restaurante.ServicioRestaurantePrx;
  private adaptador!: Ice.ObjectAdapter;
  private identidad!: Ice.Identity;
  private conexionActual: Ice.Connection | null = null;
  private temporizadorReintento: ReturnType<typeof setTimeout> | undefined;
  private _reintentoMs = 0;

  /** Milisegundos entre reintentos (también lo usa la caja para consultar boletas). */
  get reintentoMs(): number {
    return this._reintentoMs;
  }

  /** Se ejecuta una vez al arrancar la aplicación (ver app.config.ts). */
  async iniciar(): Promise<void> {
    const propiedades = IceRt.createProperties();
    for (const archivo of ['/config/web.cfg', '/config/entorno.cfg']) {
      const respuesta = await fetch(archivo, { cache: 'no-store' });
      cargarPropiedades(propiedades, await respuesta.text());
    }
    const init = new IceRt.InitializationData();
    init.properties = propiedades; // incluye ACM y timeout de invocación
    this.comunicador = IceRt.initialize(init);

    this._reintentoMs = propiedades.getPropertyAsInt('Web.ReintentoMs');
    const identidad = propiedades.getProperty('Web.Identidad');
    const puerto = propiedades.getPropertyAsInt('Web.PuertoServidor');
    this.servicio = R.ServicioRestaurantePrx.uncheckedCast(
      this.comunicador.stringToProxy(`${identidad}:ws -h ${location.hostname} -p ${puerto}`));

    // Adaptador sin endpoints: solo atiende llamadas que llegan por conexiones salientes.
    this.adaptador = await this.comunicador.createObjectAdapter('');
    this.identidad = new IceRt.Identity(IceRt.generateUUID(), '');
    this.adaptador.add(new ObservadorI((p) => this.alRecibirAviso(p)), this.identidad);

    void this.conectar(); // la aplicación se muestra aunque el servidor no esté disponible
  }

  // ------------------------------------------------------------- conexión

  private async conectar(): Promise<void> {
    try {
      const conexion = await this.servicio.ice_getConnection();
      this.conexionActual = conexion;
      conexion.setAdapter(this.adaptador); // habilita los callbacks por esta conexión
      conexion.setCloseCallback(() => {
        if (conexion === this.conexionActual) this.alPerderConexion();
      });
      // Primero suscribirse y después cargar: así no se pierde ningún cambio intermedio.
      await this.servicio.suscribir(this.identidad);
      await this.recargar();
      this._conectado.set(true);
    } catch {
      this.alPerderConexion();
    }
  }

  private alPerderConexion(): void {
    this._conectado.set(false);
    if (this.temporizadorReintento === undefined) {
      this.temporizadorReintento = setTimeout(() => {
        this.temporizadorReintento = undefined;
        void this.conectar();
      }, this._reintentoMs);
    }
  }

  private async recargar(): Promise<void> {
    const [menu, mesas, pedidos] = await Promise.all([
      this.servicio.obtenerMenu(),
      this.servicio.obtenerMesas(),
      this.servicio.obtenerPedidosActivos(),
    ]);
    this._menu.set(menu.map(aPlato));
    this._numerosMesa.set(mesas.map((m) => m.numero));
    this._pedidos.set(new Map(pedidos.map(aPedido).map((p) => [p.id, p])));
  }

  /** Callback del servidor: actualiza la lista local y avisa a los componentes. */
  private alRecibirAviso(p: Restaurante.Pedido): void {
    const pedido = aPedido(p);
    this._pedidos.update((actual) => {
      const nuevo = new Map(actual);
      if (pedido.estado === 'Pagado') nuevo.delete(pedido.id);
      else nuevo.set(pedido.id, pedido);
      return nuevo;
    });
    this._cambios.next(pedido); // la ocupación de las mesas se recalcula sola (ver `mesas`)
  }

  // ----------------------------------------------------- operaciones remotas

  /** Identificador para un pedido nuevo; se reutiliza si hay que reintentar el envío. */
  nuevaSolicitudId(): string {
    return IceRt.generateUUID();
  }

  crearPedido(numeroMesa: number, items: ItemSolicitado[], solicitudId: string): Promise<Pedido> {
    const solicitados = items.map((i) => new R.ItemSolicitado(i.platoId, i.cantidad));
    return invocar(() => this.servicio.crearPedido(numeroMesa, solicitados, solicitudId)).then(aPedido);
  }

  cambiarEstado(pedidoId: number, nuevo: EstadoPedido): Promise<void> {
    return invocar(() => this.servicio.cambiarEstado(pedidoId, R.EstadoPedido[nuevo]));
  }

  obtenerCuenta(numeroMesa: number): Promise<Cuenta> {
    return invocar(() => this.servicio.obtenerCuenta(numeroMesa)).then((c) => ({
      numeroMesa: c.numeroMesa,
      detalle: c.detalle.map(aItem),
      total: c.total,
    }));
  }

  cobrarMesa(numeroMesa: number): Promise<ResultadoPago> {
    return invocar(() => this.servicio.cobrarMesa(numeroMesa)).then((r) => ({
      pagoId: r.pagoId,
      total: r.total,
      boletaPendiente: r.boletaPendiente,
      textoBoleta: r.textoBoleta,
    }));
  }

  /** Texto de la boleta, o cadena vacía si todavía está pendiente. */
  obtenerBoleta(pagoId: number): Promise<string> {
    return invocar(() => this.servicio.obtenerBoleta(pagoId));
  }
}

// ------------------------------------------------------------- auxiliares

/** Lee un archivo de configuración Ice (líneas clave=valor; # inicia comentario). */
function cargarPropiedades(propiedades: Ice.Properties, texto: string): void {
  for (const linea of texto.split(/\r?\n/)) {
    const limpia = linea.trim();
    const igual = limpia.indexOf('=');
    if (limpia === '' || limpia.startsWith('#') || igual < 0) continue;
    propiedades.setProperty(limpia.slice(0, igual).trim(), limpia.slice(igual + 1).trim());
  }
}

/** Ejecuta una llamada remota y convierte las excepciones de Ice en Error con un mensaje legible. */
async function invocar<T>(llamada: () => PromiseLike<T>): Promise<T> {
  try {
    return await llamada();
  } catch (e) {
    if (e instanceof R.PedidoInvalido || e instanceof R.EstadoInvalido) throw new Error(e.motivo);
    if (e instanceof IceRt.LocalException) {
      throw new Error('No hay conexión con el servidor. Intenta de nuevo en unos segundos.');
    }
    throw e;
  }
}

const aPlato = (p: Restaurante.Plato): Plato => ({ id: p.id, nombre: p.nombre, precio: p.precio });
const aItem = (i: Restaurante.Item): Item => ({
  nombre: i.nombre,
  cantidad: i.cantidad,
  precioUnitario: i.precioUnitario,
});
const aPedido = (p: Restaurante.Pedido): Pedido => ({
  id: p.id,
  numeroMesa: p.numeroMesa,
  estado: p.estado.name as EstadoPedido,
  detalle: p.detalle.map(aItem),
});
