import { useState, useRef } from 'react'
import logo from './assets/image.png'
import './App.css'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:5001'

const CATEGORY_ICONS = {
  'Shot on Goal': '🎯',
  'Corner': '🚩',
  'Attack': '⚔️',
  'Defence': '🛡️',
  'Goal': '⚽',
  'Transition A-D': '🔄',
  'Transition D-A': '🔁',
  'Press': '💨',
  'Yellow Card': '🟡',
  'Throw In': '🤾',
  'Free Kick': '🥅',
}

function App() {
  const [file, setFile] = useState(null)
  const [dragOver, setDragOver] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [importingVeo, setImportingVeo] = useState(false)
  const [progress, setProgress] = useState(0)
  const [games, setGames] = useState([])
  const [selectedGame, setSelectedGame] = useState(null)
  const [error, setError] = useState(null)
  const [importMessage, setImportMessage] = useState(null)
  const inputRef = useRef()

  const handleFile = (f) => {
    if (f && f.name.endsWith('.zip')) {
      setFile(f)
      setError(null)
    }
  }

  const handleDrop = (e) => {
    e.preventDefault()
    setDragOver(false)
    handleFile(e.dataTransfer.files[0])
  }

  const mergeGames = (incomingGames) => {
    setGames((prev) => {
      const merged = [...incomingGames, ...prev]
      const deduped = []
      const seen = new Set()

      merged.forEach((game) => {
        if (seen.has(game.id)) return
        seen.add(game.id)
        deduped.push(game)
      })

      return deduped
    })
  }

  const handleUpload = async () => {
    if (!file) return
    setUploading(true)
    setProgress(0)
    setError(null)
    setImportMessage(null)

    try {
      const formData = new FormData()
      formData.append('file', file)

      const xhr = new XMLHttpRequest()
      const response = await new Promise((resolve, reject) => {
        xhr.upload.addEventListener('progress', (e) => {
          if (e.lengthComputable) {
            setProgress(Math.round((e.loaded / e.total) * 90))
          }
        })
        xhr.addEventListener('load', () => {
          setProgress(100)
          if (xhr.status >= 200 && xhr.status < 300) {
            resolve(JSON.parse(xhr.responseText))
          } else {
            const err = JSON.parse(xhr.responseText)
            reject(new Error(err.error || 'Upload failed'))
          }
        })
        xhr.addEventListener('error', () => reject(new Error('Network error')))
        xhr.open('POST', `${API_URL}/api/upload`)
        xhr.send(formData)
      })

      const game = response.game
      game.categories = game.categories.map((cat) => ({
        ...cat,
        icon: CATEGORY_ICONS[cat.type] || '🎬',
        videoUrl: cat.videoUrl ? `${API_URL}${cat.videoUrl}` : '',
      }))
      if (!game.date) game.date = new Date().toISOString().split('T')[0]

      mergeGames([game])
    } catch (err) {
      setError(err.message)
    }

    setUploading(false)
    setFile(null)
    setProgress(0)
  }

  const handleVeoImport = async () => {
    setImportingVeo(true)
    setError(null)
    setImportMessage(null)

    try {
      const response = await fetch(`${API_URL}/api/import/veo`, {
        method: 'POST',
      })

      const payload = await response.json()
      if (!response.ok) {
        throw new Error(payload.error || 'Veo import failed')
      }

      const importedGames = (payload.games || []).map((game) => ({
        ...game,
        date: game.date || new Date().toISOString().split('T')[0],
        categories: (game.categories || []).map((cat) => ({
          ...cat,
          icon: CATEGORY_ICONS[cat.type] || '🎬',
          videoUrl: cat.videoUrl ? `${API_URL}${cat.videoUrl}` : '',
        })),
      }))

      mergeGames(importedGames)

      const importedCount = importedGames.length
      const skippedCount = (payload.skipped || []).length
      setImportMessage(
        skippedCount > 0
          ? `Imported ${importedCount} match${importedCount === 1 ? '' : 'es'} from Veo. Skipped ${skippedCount}.`
          : `Imported ${importedCount} match${importedCount === 1 ? '' : 'es'} from Veo.`
      )
    } catch (err) {
      setError(err.message)
    }

    setImportingVeo(false)
  }

  const formatSize = (bytes) => {
    if (bytes < 1024) return bytes + ' B'
    if (bytes < 1048576) return (bytes / 1024).toFixed(1) + ' KB'
    return (bytes / 1048576).toFixed(1) + ' MB'
  }

  const view = selectedGame ? 'detail' : 'home'

  return (
    <>
      <header className="header">
        <img src={logo} alt="Cwmbran Celtic" className="header-logo" />
        <div className="header-text">
          <h1>Cwmbran Celtic</h1>
          <span>Film Room</span>
        </div>
      </header>

      <main className="main">
        {view === 'home' && (
          <div className="home-layout">
            <div className="upload-card">
              <h2>Upload Game Film</h2>
              <p>Upload a .zip file containing your game clips to get started.</p>

              <div className="import-actions">
                <button
                  className="secondary-btn"
                  onClick={handleVeoImport}
                  disabled={uploading || importingVeo}
                >
                  {importingVeo ? 'Importing from Veo...' : 'Import from Veo'}
                </button>
                <p className="import-help">
                  Uses a backend Playwright importer when Veo session settings are configured.
                </p>
              </div>

              <div
                className={`dropzone${dragOver ? ' drag-over' : ''}`}
                onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
                onDragLeave={() => setDragOver(false)}
                onDrop={handleDrop}
                onClick={() => inputRef.current.click()}
              >
                <div className="dropzone-icon">📁</div>
                <div className="dropzone-label">
                  Drag & drop your .zip file here, or <strong>browse</strong>
                </div>
                <div className="dropzone-hint">.zip files only</div>
                <input
                  ref={inputRef}
                  type="file"
                  accept=".zip"
                  hidden
                  onChange={(e) => handleFile(e.target.files[0])}
                />
              </div>

              {file && !uploading && (
                <>
                  <div className="file-info">
                    <div className="file-icon">📦</div>
                    <div className="file-details">
                      <div className="file-name">{file.name}</div>
                      <div className="file-size">{formatSize(file.size)}</div>
                    </div>
                    <button className="file-remove" onClick={() => setFile(null)} title="Remove file">
                      <svg width="18" height="18" viewBox="0 0 18 18" fill="none">
                        <circle cx="9" cy="9" r="9" fill="#fee2e2" />
                        <path d="M6 6l6 6M12 6l-6 6" stroke="#dc2626" strokeWidth="2" strokeLinecap="round" />
                      </svg>
                    </button>
                  </div>
                  <button className="upload-btn" onClick={handleUpload}>
                    Combine Clips
                  </button>
                </>
              )}

              {uploading && (
                <div className="upload-progress">
                  <div className="progress-bar-bg">
                    <div className="progress-bar-fill" style={{ width: `${progress}%` }} />
                  </div>
                  <div className="progress-text">
                    {progress < 90 ? `Uploading... ${progress}%` : 'Processing clips...'}
                  </div>
                </div>
              )}

              {error && (
                <div className="upload-error">
                  <p>{error}</p>
                </div>
              )}

              {importMessage && (
                <div className="upload-success">
                  <p>{importMessage}</p>
                </div>
              )}
            </div>

            {games.length > 0 && (
              <div className="games-section">
                <h2>Your Games</h2>
                <div className="games-grid">
                  {games.map((game) => (
                    <button
                      key={game.id}
                      className="game-card"
                      onClick={() => setSelectedGame(game)}
                    >
                      <div className="game-card-icon">🎬</div>
                      <div className="game-card-info">
                        <div className="game-card-name">{game.name}</div>
                        <div className="game-card-meta">
                          {game.date} · {game.categories.length} clip types
                        </div>
                      </div>
                      <div className="game-card-arrow">→</div>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {view === 'detail' && selectedGame && (
          <div className="detail-layout">
            <button className="back-btn" onClick={() => setSelectedGame(null)}>
              ← Back to Games
            </button>
            <div className="detail-header">
              <h2>{selectedGame.name}</h2>
              <p>{selectedGame.date}</p>
            </div>
            <div className="categories-grid">
              {selectedGame.categories.map((cat) => (
                <div key={cat.type} className="category-card">
                  <div className="category-card-header">
                    <div className="category-icon">{cat.icon}</div>
                    {cat.videoUrl && (
                      <button
                        className="download-btn"
                        title={`Download ${cat.type}`}
                        onClick={() => {
                          fetch(cat.videoUrl)
                            .then(res => res.blob())
                            .then(blob => {
                              const a = document.createElement('a')
                              a.href = URL.createObjectURL(blob)
                              a.download = `${selectedGame.name} - ${cat.type}.mp4`
                              a.click()
                              URL.revokeObjectURL(a.href)
                            })
                        }}
                      >
                        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><polyline points="7 10 12 15 17 10" /><line x1="12" y1="15" x2="12" y2="3" /></svg>
                      </button>
                    )}
                  </div>
                  <div className="category-name">{cat.type}</div>
                  <div className="category-video">
                    {cat.videoUrl ? (
                      <video controls src={cat.videoUrl} />
                    ) : (
                      <div className="video-placeholder">
                        <span>▶</span>
                        <p>Video ready after processing</p>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </main>
    </>
  )
}

export default App
