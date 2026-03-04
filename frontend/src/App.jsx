import { useState, useRef } from 'react'
import logo from './assets/image.png'
import './App.css'

const gameNameFromZip = (filename) => {
  const base = filename.replace(/\.zip$/i, '')
  const cleaned = base
    .replace(/[_\-]+/g, ' ')
    .replace(/([a-z])([A-Z])/g, '$1 $2')
    .trim()
  return cleaned || filename
}

const PLACEHOLDER_CATEGORIES = [
  { type: 'Goals', icon: '⚽', videoUrl: '' },
  { type: 'Corners', icon: '🚩', videoUrl: '' },
  { type: 'Free Kicks', icon: '🥅', videoUrl: '' },
  { type: 'Throw-ins', icon: '🤾', videoUrl: '' },
]

function App() {
  const [file, setFile] = useState(null)
  const [dragOver, setDragOver] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [progress, setProgress] = useState(0)
  const [games, setGames] = useState([])
  const [selectedGame, setSelectedGame] = useState(null)
  const inputRef = useRef()

  const handleFile = (f) => {
    if (f && f.name.endsWith('.zip')) {
      setFile(f)
    }
  }

  const handleDrop = (e) => {
    e.preventDefault()
    setDragOver(false)
    handleFile(e.dataTransfer.files[0])
  }

  const handleUpload = async () => {
    if (!file) return
    setUploading(true)
    setProgress(0)

    for (let i = 0; i <= 100; i += 10) {
      await new Promise((r) => setTimeout(r, 150))
      setProgress(i)
    }

    // TODO: Replace with real API call — backend returns game folders with categorized videos
    const newGame = {
      id: Date.now(),
      name: gameNameFromZip(file.name),
      date: new Date().toISOString().split('T')[0],
      categories: PLACEHOLDER_CATEGORIES,
    }
    setGames((prev) => [newGame, ...prev])
    setUploading(false)
    setFile(null)
    setProgress(0)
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
                  <div className="progress-text">Processing... {progress}%</div>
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
                  <div className="category-icon">{cat.icon}</div>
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
