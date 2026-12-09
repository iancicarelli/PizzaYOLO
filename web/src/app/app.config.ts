import {
  ApplicationConfig,
  inject,
  provideAppInitializer,
  provideZonelessChangeDetection,
} from '@angular/core';
import { provideRouter } from '@angular/router';
import { rutas } from './app.routes';
import { RestauranteService } from './servicios/restaurante.service';

export const appConfig: ApplicationConfig = {
  providers: [
    // Sin zone.js: la vista se actualiza cuando cambian las señales (signals).
    provideZonelessChangeDetection(),
    provideRouter(rutas),
    // Lee la configuración y comienza a conectarse antes de mostrar la aplicación.
    provideAppInitializer(() => inject(RestauranteService).iniciar()),
  ],
};
