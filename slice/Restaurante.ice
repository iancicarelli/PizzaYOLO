#pragma once
#include <Ice/Identity.ice>

module Restaurante
{
    enum EstadoPedido { Pendiente, EnPreparacion, Listo, Pagado };

    struct Plato { int id; string nombre; int precio; };
    sequence<Plato> ListaPlatos;

    struct Mesa { int numero; bool ocupada; };
    sequence<Mesa> ListaMesas;

    struct ItemSolicitado { int platoId; int cantidad; };
    sequence<ItemSolicitado> ListaSolicitados;

    struct Item { string nombre; int cantidad; int precioUnitario; };
    sequence<Item> ListaItems;

    struct Pedido { int id; int numeroMesa; EstadoPedido estado; ListaItems detalle; };
    sequence<Pedido> ListaPedidos;

    struct Cuenta { int numeroMesa; ListaItems detalle; int total; };
    struct ResultadoPago { int pagoId; int total; bool boletaPendiente; string textoBoleta; };

    exception PedidoInvalido { string motivo; };
    exception EstadoInvalido { string motivo; };

    // La implementa el navegador; el servidor la invoca (callback).
    interface Observador
    {
        void pedidoActualizado(Pedido p);
    };

    // La implementa el servidor Python.
    interface ServicioRestaurante
    {
        idempotent ListaPlatos obtenerMenu();
        idempotent ListaMesas obtenerMesas();
        idempotent ListaPedidos obtenerPedidosActivos();
        Pedido crearPedido(int numeroMesa, ListaSolicitados solicitados, string solicitudId)
            throws PedidoInvalido;
        void cambiarEstado(int pedidoId, EstadoPedido nuevo) throws EstadoInvalido;
        idempotent Cuenta obtenerCuenta(int numeroMesa) throws PedidoInvalido;
        ResultadoPago cobrarMesa(int numeroMesa) throws EstadoInvalido;
        idempotent string obtenerBoleta(int pagoId) throws PedidoInvalido;
        void suscribir(Ice::Identity observador);
    };

    // La implementa el servicio Java.
    interface ServicioBoletas
    {
        idempotent string emitir(int pagoId, Cuenta datos);
    };
};
