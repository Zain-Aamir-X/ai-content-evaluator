document.addEventListener('DOMContentLoaded', () => {
    
    const submitBtn = document.getElementById('submitBtn');
    const clearBtn = document.getElementById('clearBtn');
    const sampleBtn = document.getElementById('sampleBtn');
    const resultsSection = document.getElementById('resultsSection');

    // 1. Load Sample Text
    sampleBtn.addEventListener('click', function() {
        fetch('/api/sample')
            .then(res => res.json())
            .then(data => {
                if (data.status === 'success') {
                    document.getElementById('textInput').value = data.text;
                }
            });
    });

    // 2. Clear Button
    clearBtn.addEventListener('click', function() {
        document.getElementById('textInput').value = '';
        document.getElementById('fileInput').value = '';
        resultsSection.style.display = 'none';
        resultsSection.innerHTML = '';
    });

    // 3. Submit Evaluation
    submitBtn.addEventListener('click', function() {
        const textInput = document.getElementById('textInput').value.trim();
        const fileInput = document.getElementById('fileInput').files[0];
        
        if (!textInput && !fileInput) {
            alert("Please paste some text or upload a file first.");
            return;
        }

        const formData = new FormData();
        if (fileInput) {
            if (fileInput.size > 5 * 1024 * 1024) {
                alert("Error: File is too large. Maximum size is 5MB.");
                return;
            }
            formData.append('file', fileInput);
        } else {
            formData.append('text', textInput);
        }

        // Loading State
        const originalBtnText = submitBtn.innerHTML;
        submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm"></span> Processing...';
        submitBtn.disabled = true;
        
        resultsSection.style.display = 'block';
        resultsSection.innerHTML = `
            <div class="text-center my-5">
                <div class="spinner-border text-primary" style="width: 3rem; height: 3rem;"></div>
                <p class="mt-3 text-muted fw-bold">Running BERT and XGBoost Models...</p>
            </div>
        `;

        fetch('/api/evaluate', {
            method: 'POST',
            body: formData
        })
        .then(response => response.json())
        .then(data => {
            submitBtn.innerHTML = originalBtnText;
            submitBtn.disabled = false;

            if (data.status === 'success') {
                const res = data.results;
                
                // Helper for icons and colors
                const getCardData = (label) => {
                    if (label === 'Appropriate') return { bg: 'success', icon: 'fa-circle-check', text: 'Appropriate' };
                    if (label === 'Borderline') return { bg: 'warning', icon: 'fa-triangle-exclamation', text: 'Borderline' };
                    if (label === 'Possible Concern') return { bg: 'warning', icon: 'fa-triangle-exclamation', text: 'Possible Concern' };
                    return { bg: 'danger', icon: 'fa-circle-xmark', text: 'Inappropriate' };
                };

                // Calculate Overall Verdict
                const flags = [res.linguistic.label, res.cognitive.label, res.socio_emotional.label, res.moral.label];
                let verdictColor = 'success';
                let verdictIcon = 'fa-shield-check';
                let verdictMsg = '✅ Likely Appropriate: This content appears safe for early childhood.';

                if (flags.includes('Inappropriate')) {
                    verdictColor = 'danger';
                    verdictIcon = 'fa-shield-halved';
                    verdictMsg = '❌ High Concern: This content has significant developmental issues.';
                } else if (flags.includes('Borderline') || flags.includes('Possible Concern')) {
                    verdictColor = 'warning';
                    verdictIcon = 'fa-shield-exclamation';
                    verdictMsg = '⚠️ Teacher Review Required: This content has some areas of concern.';
                }

                // Build Dashboard
                resultsSection.innerHTML = `
                    <!-- Overall Verdict -->
                    <div class="alert alert-${verdictColor} shadow-sm d-flex justify-content-between align-items-center mt-4">
                        <div>
                            <h4 class="alert-heading fw-bold mb-1"><i class="fa-solid ${verdictIcon}"></i> Overall Assessment</h4>
                            <p class="mb-0">${verdictMsg}</p>
                        </div>
                        <button class="btn btn-outline-dark btn-sm no-print" onclick="window.print()">
                            <i class="fa-solid fa-print"></i> Print Report
                        </button>
                    </div>
                    
                    <div class="row">
                        ${createCard('Linguistic', res.linguistic, getCardData(res.linguistic.label), 'fa-book-open', 'primary')}
                        ${createCard('Cognitive', res.cognitive, getCardData(res.cognitive.label), 'fa-brain', 'info')}
                        ${createCard('Socio-Emotional', res.socio_emotional, getCardData(res.socio_emotional.label), 'fa-heart', 'success')}
                        ${createCard('Moral Safety', res.moral, getCardData(res.moral.label), 'fa-scale-balanced', 'secondary')}
                    </div>
                `;
            } else {
                resultsSection.innerHTML = `<div class="alert alert-danger mt-4">❌ Evaluation Failed: ${data.message}</div>`;
            }
        })
        .catch(error => {
            console.error('Error:', error);
            submitBtn.innerHTML = originalBtnText;
            submitBtn.disabled = false;
            resultsSection.innerHTML = `<div class="alert alert-danger mt-4">❌ Network Error. Please try again.</div>`;
        });
    });

    // Helper function to generate HTML for a single card
    function createCard(title, data, cardData, icon, borderColor) {
        return `
            <div class="col-md-6 mb-4">
                <div class="card h-100 border-start border-5 border-${borderColor} shadow-sm">
                    <div class="card-body position-relative">
                        <div class="d-flex justify-content-between align-items-start mb-2">
                            <h5 class="card-title text-${borderColor} mb-0">
                                <i class="fa-solid ${icon} me-2"></i>${title}
                            </h5>
                            <span class="badge bg-${cardData.bg} px-3 py-2 fs-6 rounded-pill">
                                <i class="fa-solid ${cardData.icon} me-1"></i> ${cardData.text}
                            </span>
                        </div>
                        <p class="card-text text-muted small mt-3">${data.feedback}</p>
                    </div>
                </div>
            </div>
        `;
    }
});