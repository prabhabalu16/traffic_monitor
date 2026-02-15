// Tab switching
document.getElementById('dashboard-tab').addEventListener('click', function(e) {
    e.preventDefault();
    document.getElementById('dashboard-section').style.display = 'block';
    document.getElementById('reports-section').style.display = 'none';
    document.querySelector('#sidebar li.active').classList.remove('active');
    this.parentElement.classList.add('active');
});

document.getElementById('reports-tab').addEventListener('click', function(e) {
    e.preventDefault();
    document.getElementById('dashboard-section').style.display = 'none';
    document.getElementById('reports-section').style.display = 'block';
    document.querySelector('#sidebar li.active').classList.remove('active');
    this.parentElement.classList.add('active');
    loadViolations();
});

// Chart initialization
const ctx = document.getElementById('countChart').getContext('2d');
const chart = new Chart(ctx, {
    type: 'line',
    data: {
        labels: [],
        datasets: [{
            label: 'Total Vehicles',
            data: [],
            borderColor: '#3498db',
            backgroundColor: 'rgba(52,152,219,0.1)',
            borderWidth: 3,
            pointBackgroundColor: '#2c3e50',
            tension: 0.3,
            fill: true
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
            legend: { display: false }
        },
        scales: {
            y: { beginAtZero: true, grid: { color: '#e9ecef' } },
            x: { grid: { display: false } }
        }
    }
});

// Update stats every 2 seconds
function updateStats() {
    fetch('/stats')
        .then(res => res.json())
        .then(data => {
            // Update direction boxes
            let boxesHtml = '';
            const order = ['north', 'south', 'east', 'west'];
            const colors = { 'green': '#2ecc71', 'red': '#e74c3c', 'off': '#95a5a6' };
            for (let lane of order) {
                if (data.counts.hasOwnProperty(lane)) {
                    let count = data.counts[lane];
                    let light = data.lights[lane];
                    let color = colors[light] || '#95a5a6';
                    boxesHtml += `
                        <div class="direction-box" style="border-left-color: ${color};">
                            <span class="direction-name">${lane.toUpperCase()}</span>
                            <div class="d-flex align-items-center">
                                <span class="direction-count me-3">${count}</span>
                                <span class="light-indicator" style="background: ${color};"></span>
                            </div>
                        </div>
                    `;
                }
            }
            document.getElementById('direction-boxes').innerHTML = boxesHtml;

            // Update alerts
            let alertsHtml = '';
            data.alerts.forEach(alert => {
                alertsHtml += `<li class="list-group-item">${alert}</li>`;
            });
            document.getElementById('alerts-list').innerHTML = alertsHtml;

            // Update chart
            chart.data.labels.push(new Date().toLocaleTimeString());
            chart.data.datasets[0].data.push(data.total);
            if (chart.data.labels.length > 20) {
                chart.data.labels.shift();
                chart.data.datasets[0].data.shift();
            }
            chart.update();
        });
}

setInterval(updateStats, 2000);

// Load violations for reports
function loadViolations() {
    fetch('/violations')
        .then(res => res.json())
        .then(data => {
            let rows = '';
            data.forEach(v => {
                let filename = v.image.split('/').pop();
                rows += `<tr>
                    <td><strong>${v.plate}</strong></td>
                    <td>${v.speed.toFixed(1)} km/h</td>
                    <td>${v.timestamp}</td>
                    <td><a href="/snapshots/${filename}" target="_blank" class="btn btn-sm btn-outline-primary"><i class="fas fa-image"></i> View</a></td>
                </tr>`;
            });
            document.getElementById('violations-table').innerHTML = rows;
        });
}

// Initial load of violations if reports tab is active? Not needed.