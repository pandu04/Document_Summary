// src/App.tsx
import React, { useState, useCallback } from 'react';
import './App.css';
import { useDropzone } from 'react-dropzone';
import axios from 'axios';

interface SummaryResponse {
  summary: string;
}

function App() {
  // State management
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [summary, setSummary] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [summaryLength, setSummaryLength] = useState<'short' | 'medium' | 'long'>('long');

  // --- Dropzone Configuration ---
  const onDrop = useCallback((acceptedFiles: File[]) => {
    setError(null);
    if (acceptedFiles && acceptedFiles.length > 0) {
      setSelectedFile(acceptedFiles[0]);
    }
  }, []);

  // --- Added 'open' ---
  const { getRootProps, getInputProps, isDragActive, open } = useDropzone({
    onDrop,
    noClick: true, // We have a custom button, so disable click on the main dropzone
    noKeyboard: true,
    accept: {
      'application/pdf': ['.pdf'],
      'image/jpeg': ['.jpeg', '.jpg'],
      'image/png': ['.png'],
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx']
    },
    maxFiles: 1,
    onDropRejected: () => {
      setError('File type not allowed. Please upload a PDF, PNG, JPG, or JPEG.');
    }
  });

  // --- Handle Summary Generation ---
  const handleSummarize = async () => {
    if (!selectedFile) {
      setError('Please select a file first.');
      return;
    }

    setLoading(true);
    setError(null);
    setSummary('');

    const formData = new FormData();
    formData.append('file', selectedFile);
    formData.append('length', summaryLength);

    try {
      const response = await axios.post<SummaryResponse>('http://localhost:5000/summarize', formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });
      setSummary(response.data.summary);
    } catch (err) {
      console.error('Error during summarization:', err);
      let errorMessage = 'An error occurred during summarization.';
      if (axios.isAxiosError(err) && err.response) {
        errorMessage = err.response.data?.error || err.response.data || errorMessage;
      }
      setError(errorMessage);
    } finally {
      setLoading(false);
    }
  };

  // --- Handle Summary Length Change ---
  const handleLengthChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    setSummaryLength(event.target.value as 'short' | 'medium' | 'long');
  };

  return (
    <div className="App">
      {/* Sidebar */}
      {/* <aside className="sidebar">
        <div className="sidebar-header">
          <div className="logo">SummariseAI</div>

          <button className="upload-btn" onClick={open}>
            + Upload PDF
          </button>

          <button
            className="login-btn"
            onClick={() => alert('Login feature is not implemented yet.')}
          >
            Login
          </button>
        </div>

        <nav className="sidebar-nav">
          <ul>
            <li><span>💬 Chats</span></li>
            <li><span>+ Start your first chat</span></li>
            <li><span>📁 Folders</span></li>
            <li><span>+ New folder</span></li>
            <li><span>🛠️ Tools</span></li>
            <li><span>📝 AI Writer</span></li>
            <li><span>🔍 AI Detector</span></li>
            <li><span>▶️ YouTube Chat</span></li>
            <li><span>🎓 AI Scholar</span></li>
            <li><span>⬇️ Windows app</span></li>
            <li><span>📱 Mobile app</span></li>
          </ul>
        </nav>

        <div className="sidebar-footer">
          <p>Sign up for free to save your chat history</p>

          <button
            className="signup-btn"
            onClick={() => alert('Signup feature is not implemented yet.')}
          >
            Sign up
          </button>
        </div>
      </aside> */}

      {/* Main Content */}
      <main className="main-content">
        <header className="main-header">
          <div className="awards">
            <div className="award">
              <span>#1 PDF Chat AI</span>
              <span>Original</span>
            </div>
            <div className="award">
              <span>Q's answered every day</span>
              <span>1,000,000+</span>
            </div>
            <div className="award">
              <span>Gen AI apps of 2024</span>
              <span>Top 50</span>
            </div>
          </div>
          <h1>DOCUMENT <span className="highlight">Summary</span></h1>
          <p className="tagline">
            Quick and accurate summaries. Understand any document within seconds
            — including scanned files.
          </p>
          <div className="testimonials">
            <div className="avatar-group">
              <img
                src="https://placehold.co/30x30/E9D5FF/8B5CF6?text=J"
                alt="User Avatar J"
                onError={(e) =>
                  (e.currentTarget.src = "https://placehold.co/30x30?text=J")
                }
              />
              <img
                src="https://placehold.co/30x30/C4B5FD/4338CA?text=A"
                alt="User Avatar A"
                onError={(e) =>
                  (e.currentTarget.src = "https://placehold.co/30x30?text=A")
                }
              />
              <img
                src="https://placehold.co/30x30/A5B4FC/3730A3?text=M"
                alt="User Avatar M"
                onError={(e) =>
                  (e.currentTarget.src = "https://placehold.co/30x30?text=M")
                }
              />
              <img
                src="https://placehold.co/30x30/DDD6FE/4F46E5?text=S"
                alt="User Avatar S"
                onError={(e) =>
                  (e.currentTarget.src = "https://placehold.co/30x30?text=S")
                }
              />
            </div>
            <p>Loved by 10M+ Researchers</p>
          </div>
        </header>

        {/* Upload Area */}
        <section
          {...getRootProps()}
          className={`upload-area ${isDragActive ? 'active' : ''}`}
        >
          <div className="upload-box" onClick={open}>
            <input {...getInputProps()} />
            <div className="upload-icon" aria-hidden>
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                <path d="M7 10V9C7 6.23858 9.23858 4 12 4C14.7614 4 17 6.23858 17 9V10C19.2091 10 21 11.7909 21 14C21 16.2091 19.2091 18 17 18H7C4.79086 18 3 16.2091 3 14C3 11.7909 4.79086 10 7 10Z"
                  stroke="#8B5CF6"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                <path d="M12 12V16" stroke="#8B5CF6" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                <path d="M9 14L12 11L15 14" stroke="#8B5CF6" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
              </svg>
            </div>
            <p>{selectedFile ? `Selected: ${selectedFile.name}` : 'Click to upload, or drag PDF here'}</p>
          </div>

          {/* Removed redundant .file-info div */}
        </section>

        {/* Summary Options & Button */}
        <section className="options-section">
          <div className="length-selection">
            <label>
              <input
                type="radio"
                value="short"
                checked={summaryLength === 'short'}
                onChange={handleLengthChange}
              />
              Short
            </label>

            <label>
              <input
                type="radio"
                value="medium"
                checked={summaryLength === 'medium'}
                onChange={handleLengthChange}
              />
              Medium
            </label>

            <label>
              <input
                type="radio"
                value="long"
                checked={summaryLength === 'long'}
                onChange={handleLengthChange}
              />
              Long
            </label>
          </div>
          <button onClick={handleSummarize} disabled={loading || !selectedFile}>
            {loading ? 'Generating Summary...' : 'Generate Summary'}
          </button>
        </section>

        {/* Error Display */}
        {error && <div className="error-message">{error}</div>}

        {/* Loading State */}
        {loading && <div className="loading">Processing...</div>}

        {/* Summary Display */}
        {summary && (
          <section className="summary-section">
            <h2>Generated Summary:</h2>
            <div className="summary-output">
              {summary.split('\n').map((line, i) => (
                <p key={i}>{line}</p>
              ))}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}

export default App;