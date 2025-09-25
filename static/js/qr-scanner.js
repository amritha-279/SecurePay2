// QR Scanner JavaScript using HTML5 QR Code Library

class QRScanner {
    constructor() {
        this.video = document.getElementById('video');
        this.canvas = document.getElementById('canvas');
        this.startButton = document.getElementById('start-camera');
        this.stopButton = document.getElementById('stop-camera');
        this.scannerSection = document.getElementById('scanner-section');
        this.resultSection = document.getElementById('result-section');
        this.resultMessage = document.getElementById('result-message');
        this.paymentSection = document.getElementById('payment-section');
        this.merchantDetails = document.getElementById('merchant-details');
        this.proceedButton = document.getElementById('proceed-payment');
        this.scanAgainButton = document.getElementById('scan-again');
        
        this.isScanning = false;
        this.stream = null;
        this.scanInterval = null;
        this.currentMerchantInfo = null;
        this.currentOrderInfo = null;
        
        this.initializeEventListeners();
    }

    initializeEventListeners() {
        this.startButton.addEventListener('click', () => this.startCamera());
        this.stopButton.addEventListener('click', () => this.stopCamera());
        this.scanAgainButton.addEventListener('click', () => this.resetScanner());
        this.proceedButton.addEventListener('click', () => this.proceedToPayment());
    }

    async startCamera() {
        try {
            this.stream = await navigator.mediaDevices.getUserMedia({
                video: { 
                    facingMode: 'environment',
                    width: { ideal: 640 },
                    height: { ideal: 480 }
                }
            });
            
            this.video.srcObject = this.stream;
            this.video.play();
            
            this.startButton.style.display = 'none';
            this.stopButton.style.display = 'inline-block';
            
            this.isScanning = true;
            this.startScanning();
            
        } catch (error) {
            console.error('Error accessing camera:', error);
            this.showError('Unable to access camera. Please ensure camera permissions are granted.');
        }
    }

    stopCamera() {
        if (this.stream) {
            this.stream.getTracks().forEach(track => track.stop());
            this.stream = null;
        }
        
        this.video.srcObject = null;
        this.isScanning = false;
        
        if (this.scanInterval) {
            clearInterval(this.scanInterval);
            this.scanInterval = null;
        }
        
        this.startButton.style.display = 'inline-block';
        this.stopButton.style.display = 'none';
    }

    startScanning() {
        // Use a simple interval-based approach for QR detection
        this.scanInterval = setInterval(() => {
            if (this.isScanning && this.video.videoWidth > 0) {
                this.captureAndAnalyze();
            }
        }, 500); // Scan every 500ms
    }

    captureAndAnalyze() {
        const canvas = document.createElement('canvas');
        const context = canvas.getContext('2d');
        
        canvas.width = this.video.videoWidth;
        canvas.height = this.video.videoHeight;
        
        context.drawImage(this.video, 0, 0, canvas.width, canvas.height);
        
        // Try to detect QR code using a simple approach
        // In a real implementation, you would use a QR code detection library
        // For demo purposes, we'll simulate QR detection
        this.simulateQRDetection(canvas);
    }

    simulateQRDetection(canvas) {
        // This is a simulation - in real implementation, use libraries like:
        // - jsQR
        // - qr-scanner
        // - ZXing-js
        
        // For demo, we'll create a manual input for QR data
        if (!document.getElementById('manual-qr-input')) {
            this.createManualInput();
        }
    }

    createManualInput() {
        const inputContainer = document.createElement('div');
        inputContainer.id = 'manual-qr-input';
        inputContainer.innerHTML = `
            <div style="background: white; padding: 1rem; border-radius: 8px; margin: 1rem 0;">
                <h4>Demo Mode - Manual QR Input</h4>
                <p>Enter QR code data manually or paste it here:</p>
                <textarea id="qr-data-input" rows="3" style="width: 100%; padding: 8px; border: 1px solid #ccc; border-radius: 4px;" placeholder='{"merchant_id":"demo123","merchant_email":"demo@example.com","business_name":"Demo Business"}'></textarea>
                <button onclick="qrScanner.processQRData(document.getElementById('qr-data-input').value)" class="btn btn-primary" style="margin-top: 8px;">Process QR Data</button>
            </div>
        `;
        
        this.scannerSection.appendChild(inputContainer);
    }

    async processQRData(qrData) {
        if (!qrData || qrData.trim() === '') {
            this.showError('No QR data provided');
            return;
        }

        try {
            // Stop scanning
            this.stopCamera();
            
            // Show loading
            this.showResult('Validating QR code...', 'info');
            
            // Send QR data for validation
            const response = await fetch('/validate_qr', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ qr_data: qrData })
            });
            
            const result = await response.json();
            
            if (result.valid) {
                this.showSuccess(result);
            } else {
                this.showError(result.message || 'Invalid QR code');
            }
            
        } catch (error) {
            console.error('Error validating QR code:', error);
            this.showError('Error validating QR code. Please try again.');
        }
    }

    showSuccess(result) {
        this.currentMerchantInfo = result.merchant_info;
        this.currentOrderInfo = result.razorpay_order;
        
        this.showResult(result.message, 'success');
        
        if (this.currentMerchantInfo) {
            this.merchantDetails.innerHTML = `
                <p><strong>Business:</strong> ${this.currentMerchantInfo.business_name}</p>
                <p><strong>Merchant ID:</strong> ${this.currentMerchantInfo.merchant_id}</p>
            `;
            this.paymentSection.style.display = 'block';
        }
        
        this.showResultSection();
    }

    showError(message) {
        this.showResult(message, 'error');
        this.paymentSection.style.display = 'none';
        this.showResultSection();
    }

    showResult(message, type) {
        this.resultMessage.textContent = message;
        this.resultMessage.className = `result-message result-${type}`;
    }

    showResultSection() {
        this.scannerSection.style.display = 'none';
        this.resultSection.style.display = 'block';
    }

    resetScanner() {
        this.resultSection.style.display = 'none';
        this.scannerSection.style.display = 'block';
        this.paymentSection.style.display = 'none';
        this.currentMerchantInfo = null;
        this.currentOrderInfo = null;
        
        // Remove manual input if exists
        const manualInput = document.getElementById('manual-qr-input');
        if (manualInput) {
            manualInput.remove();
        }
    }

    proceedToPayment() {
        if (!this.currentMerchantInfo) {
            this.showError('No merchant information available');
            return;
        }

        // In a real implementation, integrate with Razorpay
        // For demo purposes, show a success message
        if (confirm(`Proceed with payment to ${this.currentMerchantInfo.business_name}?`)) {
            // Simulate payment success
            this.simulatePaymentSuccess();
        }
    }

    simulatePaymentSuccess() {
        // In real implementation, this would handle Razorpay payment
        this.showResult('Payment simulation successful! In a real app, this would redirect to UPI payment.', 'success');
        this.paymentSection.style.display = 'none';
        
        // Add option to make another payment
        setTimeout(() => {
            if (confirm('Payment completed! Would you like to scan another QR code?')) {
                this.resetScanner();
            } else {
                window.location.href = '/';
            }
        }, 2000);
    }
}

// Initialize QR Scanner when page loads
let qrScanner;
document.addEventListener('DOMContentLoaded', function() {
    qrScanner = new QRScanner();
});

// Make scanner available globally
window.qrScanner = qrScanner;