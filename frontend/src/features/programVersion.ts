// Program version of this build (#162). The MSI build sets VITE_ROUTERIDE_VERSION (installer/windows/build.ps1);
// vite.config.ts fills in a development value otherwise.
export const programVersion: string = import.meta.env.VITE_ROUTERIDE_VERSION || 'Entwicklung'
