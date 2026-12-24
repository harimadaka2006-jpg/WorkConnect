const SIZE = 512

/**
 * Turn any picture the browser can open into a small square JPEG. Redrawing it
 * also drops hidden details such as where a phone photo was taken.
 */
export async function squarePhoto(file: Blob): Promise<Blob> {
  const image = await createImageBitmap(file)
  try {
    const side = Math.min(image.width, image.height)
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = Math.min(SIZE, side)
    const context = canvas.getContext('2d')
    if (!context) throw new Error('Canvas is not available')
    // JPEG has no transparency; without this, clear areas turn black.
    context.fillStyle = '#fff'
    context.fillRect(0, 0, canvas.width, canvas.height)
    context.imageSmoothingQuality = 'high'
    context.drawImage(image, (image.width - side) / 2, (image.height - side) / 2, side, side, 0, 0, canvas.width, canvas.height)
    return await new Promise((resolve, reject) =>
      canvas.toBlob(blob => (blob ? resolve(blob) : reject(new Error('Could not save the picture'))), 'image/jpeg', 0.85),
    )
  } finally {
    image.close()
  }
}
