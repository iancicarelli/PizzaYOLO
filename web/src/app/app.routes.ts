import { Routes } from '@angular/router';
import { CajaComponent } from './paginas/caja.component';
import { CocinaComponent } from './paginas/cocina.component';
import { GarzonComponent } from './paginas/garzon.component';
import { InicioComponent } from './paginas/inicio.component';

/** Una ruta por rol y una pantalla de inicio para elegirlo. */
export const rutas: Routes = [
  { path: '', component: InicioComponent, title: 'Restaurante' },
  { path: 'garzon', component: GarzonComponent, title: 'Garzón' },
  { path: 'cocina', component: CocinaComponent, title: 'Cocina' },
  { path: 'caja', component: CajaComponent, title: 'Caja' },
  { path: '**', redirectTo: '' },
];
