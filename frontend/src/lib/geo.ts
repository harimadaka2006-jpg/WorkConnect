export interface Coordinates {
  latitude: number
  longitude: number
}

export type GeoFailure = 'unsupported' | 'denied' | 'unavailable'

/**
 * Ask the browser for the current position. Only called after the user taps a
 * "use my location" control, so the permission prompt is never a surprise.
 * Coordinates are rounded to ~100 m before they leave the device.
 */
export function currentPosition(timeoutMs = 15_000): Promise<Coordinates> {
  return new Promise((resolve, reject) => {
    if (typeof navigator === 'undefined' || !('geolocation' in navigator)) {
      reject('unsupported' satisfies GeoFailure)
      return
    }
    navigator.geolocation.getCurrentPosition(
      pos =>
        resolve({
          latitude: Number(pos.coords.latitude.toFixed(3)),
          longitude: Number(pos.coords.longitude.toFixed(3)),
        }),
      err => reject((err.code === err.PERMISSION_DENIED ? 'denied' : 'unavailable') satisfies GeoFailure),
      { enableHighAccuracy: false, timeout: timeoutMs, maximumAge: 10 * 60_000 },
    )
  })
}
