// ─────────── JWT Auth Helpers ───────────
function getToken() {
    return localStorage.getItem('jwt_token');
}

function authHeaders() {
    const token = getToken();
    return {
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {})
    };
}

async function handleResponse(response) {
    if (response.status === 401) {
        localStorage.removeItem('jwt_token');
        window.location.href = '/static/login.html';
        throw new Error('Session expired. Please log in again.');
    }
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'An error occurred');
    return data;
}

// ─────────── Page guard ───────────
const authCheckPromise = (async () => {
    if (window.location.pathname.includes('login.html')) return true;
    document.documentElement.style.visibility = 'hidden';
    const token = getToken();
    if (!token) {
        window.location.replace('/static/login.html');
        return false;
    }
    try {
        const resp = await fetch('/api/check-session', { headers: authHeaders() });
        if (!resp.ok) {
            localStorage.removeItem('jwt_token');
            window.location.replace('/static/login.html');
            return false;
        }
        document.documentElement.style.visibility = 'visible';
        return true;
    } catch (e) {
        localStorage.removeItem('jwt_token');
        window.location.replace('/static/login.html');
        return false;
    }
})();

// ─────────── Format helpers ───────────
function formatDate(dateString) {
    return new Date(dateString).toLocaleDateString('en-IN', { year: 'numeric', month: 'long', day: 'numeric' });
}
function formatTime(timeString) {
    return new Date(`1970-01-01T${timeString}`).toLocaleTimeString('en-IN', { hour: 'numeric', minute: 'numeric', hour12: true });
}
function formatFee(amount) {
    return '₹' + Number(amount).toLocaleString('en-IN', { minimumFractionDigits: 0 });
}

// ─────────── WhatsApp Message Send ───────────
function sendWhatsAppMessage(mobile, name, seatNumber, completionDate = '') {
    // Clean mobile number - remove +91 or 0 prefix
    let cleanMobile = mobile.toString().trim();
    cleanMobile = cleanMobile.replace(/^\+91/, '').replace(/^0/, '');
    const whatsappNumber = '91' + cleanMobile;
    const completionText = completionDate ? `\nMonth completion date: *${formatDate(completionDate)}*\n` : '';

    const message = 
`🙏 Namaskar ${name} ji,

MS Library ki taraf se aapko yaad dilaya ja raha hai:

📚 Aapki *Seat No. ${seatNumber}* ka ek mahina poora ho chuka hai.

Kripya jald se apni fee jama karein, warna aapki seat kisi aur ko allot kar di jayegi. ⚠️

---

Dear ${name},

This is a reminder from *MS Library*:

Your *Seat No. ${seatNumber}* subscription of 1 month is now complete.${completionText}Please renew your fee immediately, otherwise your seat will be allotted to someone else.

Thank you,
📖 MS Library Management`;

    const encodedMessage = encodeURIComponent(message);
    const whatsappURL = `https://wa.me/${whatsappNumber}?text=${encodedMessage}`;
    window.open(whatsappURL, '_blank');
}

let completedBookingsCache = [];

function sendWhatsAppToCompletedStudents() {
    if (!completedBookingsCache.length) {
        alert('No month-completed students found.');
        return;
    }
    if (!confirm(`Open WhatsApp reminder chats for ${completedBookingsCache.length} students?`)) return;

    completedBookingsCache.forEach((booking, index) => {
        setTimeout(() => {
            sendWhatsAppMessage(booking.mobile, booking.name, booking.seat_number, booking.completion_date);
        }, index * 500);
    });
}

async function sendAllSMS(event) {
    event?.stopPropagation();
    const dueCount = completedBookingsCache.length;
    if (!dueCount) {
        alert('No month-completed students found.');
        return;
    }
    if (!confirm(`Send SMS reminders to all due students now? Total: ${dueCount}`)) return;

    const button = document.getElementById('sendAllSmsBtn');
    const resultDiv = document.getElementById('sendAllSmsResult');
    if (button) {
        button.disabled = true;
        button.textContent = 'Sending SMS...';
    }
    if (resultDiv) resultDiv.innerHTML = '<div class="success">Sending reminders, please wait...</div>';
    try {
        const resp = await fetch('/send-all-renewal-sms/', { method: 'POST', headers: authHeaders() });
        const data = await handleResponse(resp);
        const sentText = data.sent?.length
            ? data.sent.map(s => `${s.name} (Seat ${s.seat_number}, ${s.stage})`).join(', ')
            : 'None';
        const dueText = data.manual_deactivation_due?.length
            ? data.manual_deactivation_due.map(s => `${s.name} (Seat ${s.seat_number})`).join(', ')
            : 'None';
        const failedText = data.failed?.length
            ? data.failed.map(s => `${s.name} (Seat ${s.seat_number})`).join(', ')
            : 'None';
        const summary = `Sent: ${data.sent?.length || 0}, Failed: ${data.failed?.length || 0}, Manual deactivate due: ${data.manual_deactivation_due?.length || 0}`;
        if (resultDiv) {
            resultDiv.innerHTML = `<div class="${data.failed?.length ? 'error' : 'success'}">
                ${summary}<br>
                Sent: ${sentText}<br>
                Failed: ${failedText}<br>
                Manual deactivate due: ${dueText}
            </div>`;
        }
        alert(summary);
        getAllBookings();
        getCompletedOneMonthBookings();
        getMonthlyCollection();
    } catch (e) {
        if (resultDiv) resultDiv.innerHTML = `<div class="error">Error: ${e.message}</div>`;
        alert(`Error: ${e.message}`);
    } finally {
        if (button) {
            button.disabled = false;
            button.textContent = 'Send All SMS';
        }
    }
}

async function autoSendSMS(event) {
    return sendAllSMS(event);
}

// ─────────── Logout ───────────
document.getElementById('logoutBtn')?.addEventListener('click', async () => {
    try {
        await fetch('/api/logout', { headers: authHeaders() });
    } catch (e) {
        // Local logout should still happen even if the server is unreachable.
    }
    localStorage.removeItem('jwt_token');
    window.location.href = '/static/login.html';
});

// ─────────── Dropdowns ───────────
function toggleDropdown(id) {
    const el = document.getElementById(id);
    el.classList.toggle('show');
    el.style.maxHeight = el.classList.contains('show') ? el.scrollHeight + 300 + 'px' : null;
}

function toggleBookingForm() {
    const form = document.getElementById('bookingForm');
    form.classList.toggle('show');
}

// ─────────── Available Seats ───────────
async function checkAvailableSeats() {
    const startTime = document.getElementById('startTime').value;
    const endTime = document.getElementById('endTime').value;
    const div = document.getElementById('availableSeats');
    if (!startTime || !endTime) return;
    try {
        const resp = await fetch(`/available-seats/?start_time=${startTime}&end_time=${endTime}`, { headers: authHeaders() });
        const seats = await handleResponse(resp);
        div.innerHTML = `<strong>Available Seats:</strong> ${seats.join(', ')}`;
    } catch (e) {
        div.innerHTML = `<div class="error">Error: ${e.message}</div>`;
    }
}

// ─────────── Editing state ───────────
let editingBookingId = null;
let pendingRenewBookingId = null;

function getMissingRenewFields(booking) {
    const fields = [
        ['name', 'Name'],
        ['father_name', 'Father name'],
        ['mobile', 'Mobile'],
        ['address', 'Address'],
        ['seat_number', 'Seat number'],
        ['start_time', 'Start time'],
        ['end_time', 'End time'],
        ['admission_date', 'Admission date']
    ];
    const missing = fields
        .filter(([key]) => booking[key] === undefined || booking[key] === null || booking[key] === '' || booking[key] === 0)
        .map(([, label]) => label);
    if (!Number(booking.fee_paid || 0)) missing.push('Renewal fee');
    return missing;
}

function fillBookingForm(booking) {
    document.getElementById('name').value = booking.name || '';
    document.getElementById('fatherName').value = booking.father_name || '';
    document.getElementById('mobile').value = booking.mobile || '';
    document.getElementById('address').value = booking.address || '';
    document.getElementById('seatNumber').value = booking.seat_number || '';
    document.getElementById('startTime').value = booking.start_time || '';
    document.getElementById('endTime').value = booking.end_time || '';
    document.getElementById('admissionDate').value = booking.admission_date || '';
    document.getElementById('feePaid').value = booking.fee_paid || '';
}

// ─────────── Book / Update Seat ───────────
async function bookSeat() {
    const name = document.getElementById('name').value.trim();
    const fatherName = document.getElementById('fatherName').value.trim();
    const mobile = document.getElementById('mobile').value.trim();
    const address = document.getElementById('address').value.trim();
    const seatNumber = parseInt(document.getElementById('seatNumber').value);
    const startTime = document.getElementById('startTime').value;
    const endTime = document.getElementById('endTime').value;
    const admissionDate = document.getElementById('admissionDate').value;
    const feePaid = parseFloat(document.getElementById('feePaid').value || 0);
    const resultDiv = document.getElementById('bookingResult');

    if (!name || !mobile || !address || !seatNumber || !startTime || !endTime || !admissionDate) {
        resultDiv.innerHTML = `<div class="error">Please fill all required fields.</div>`;
        return;
    }
    if (pendingRenewBookingId && !fatherName) {
        resultDiv.innerHTML = `<div class="error">Please enter father name before renewing.</div>`;
        return;
    }
    if (pendingRenewBookingId && (!feePaid || feePaid <= 0)) {
        resultDiv.innerHTML = `<div class="error">Please enter the renewal fee before renewing.</div>`;
        return;
    }

    const formData = { name, father_name: fatherName, mobile, address, seat_number: seatNumber, start_time: startTime, end_time: endTime, admission_date: admissionDate, fee_paid: feePaid };
    const endpoint = editingBookingId ? `/bookings/${editingBookingId}` : `/book-seat/`;
    const method = editingBookingId ? 'PUT' : 'POST';

    try {
        const resp = await fetch(endpoint, { method, headers: authHeaders(), body: JSON.stringify(formData) });
        await handleResponse(resp);
        if (pendingRenewBookingId) {
            const renewResp = await fetch(`/bookings/${pendingRenewBookingId}/renew`, {
                method: 'POST',
                headers: authHeaders(),
                body: JSON.stringify({ fee_paid: feePaid })
            });
            await handleResponse(renewResp);
        }
        resultDiv.innerHTML = `<div class="success">
            ✅ ${editingBookingId ? 'Booking updated' : 'Booking created'} successfully!<br>
            ${pendingRenewBookingId ? 'Renewal completed after updating missing fields.<br>' : ''}
            Name: ${name} &nbsp;|&nbsp; Seat: ${seatNumber}<br>
            Time: ${formatTime(startTime)} – ${formatTime(endTime)}<br>
            Admission: ${formatDate(admissionDate)} &nbsp;|&nbsp; Fee Paid: ${formatFee(feePaid)}
        </div>`;
        resetForm();
        getAllBookings();
        getCompletedOneMonthBookings();
        getMonthlyCollection();
    } catch (e) {
        resultDiv.innerHTML = `<div class="error">Error: ${e.message}</div>`;
    }
}

function resetForm() {
    ['name','fatherName','mobile','address','seatNumber','startTime','endTime','admissionDate','feePaid']
        .forEach(id => { const el = document.getElementById(id); if (el) el.value = ''; });
    document.querySelector('.submit-btn').textContent = 'Book Seat';
    editingBookingId = null;
    pendingRenewBookingId = null;
}

// ─────────── All Bookings ───────────
async function getAllBookings() {
    const div = document.getElementById('allBookingsResult');
    if (!div) return;
    try {
        const resp = await fetch('/bookings/', { headers: authHeaders() });
        const bookings = await handleResponse(resp);
        const activeCount = document.getElementById('activeStudentCount');
        if (activeCount) activeCount.textContent = `Total Admissions: ${bookings.length}`;
        const activeSummary = bookings.length
            ? `<div class="active-summary">
                    <strong>Total Admissions: ${bookings.length}</strong>
               </div>`
            : '';
        div.innerHTML = bookings.length === 0
            ? '<div class="success">No current bookings</div>'
            : activeSummary + bookings.map(b => `
                <div class="booking-item">
                    <div class="booking-info">
                        <div><strong>Seat ${b.seat_number}</strong> &nbsp; ${b.name}</div>
                        <div>${formatDate(b.admission_date)} &nbsp; ${formatTime(b.start_time)} – ${formatTime(b.end_time)}</div>
                        <div>💰 Fee Paid: <span class="fee-badge">${formatFee(b.fee_paid)}</span></div>
                        <button class="edit-btn" onclick="editBooking('${b.id}')">Edit</button>
                        <button class="delete-btn" onclick="deleteBooking('${b.id}')">Cancel</button>
                    </div>
                </div>`).join('');
    } catch (e) {
        div.innerHTML = `<div class="error">Error: ${e.message}</div>`;
    }
}

// ─────────── Expired Bookings (1 month done) ───────────
async function getCompletedOneMonthBookings() {
    const div = document.getElementById('expiredBookings');
    if (!div) return;
    try {
        const resp = await fetch('/completed-one-month-bookings/', { headers: authHeaders() });
        const data = await handleResponse(resp);
        completedBookingsCache = data;
        const smsAllButton = '<button class="auto-sms-btn" onclick="sendAllSMS(event)">Send All SMS</button>';
        const whatsappAllButton = '<button class="whatsapp-all-btn" onclick="sendWhatsAppToCompletedStudents()">WhatsApp All</button>';
        div.innerHTML = data.length === 0
            ? '<div>✅ Koi expired booking nahi hai</div>'
            : smsAllButton + whatsappAllButton + data.map(b => `
                <div class="expired-booking-item">
                    <strong>${b.name}</strong> — Seat ${b.seat_number}<br>
                    📱 ${b.mobile}<br>
                    Completed: ${formatDate(b.completion_date)}<br>
                    Reminder: <strong>${formatReminderStage(b.reminder_stage)}</strong><br>
                    Deactivate date: ${formatDate(b.deactivate_on)}<br>
                    <button class="sms-btn" onclick="sendWhatsAppMessage('${b.mobile}', '${b.name}', ${b.seat_number}, '${b.completion_date}')">
                        💬 WhatsApp Message Bhejo
                    </button>
                    <button class="edit-btn" onclick="renewBooking('${b.id}')">Renew</button>
                    <button class="delete-btn" onclick="deactivateBooking('${b.id}', '${b.name}', ${b.seat_number})">Deactivate</button>
                </div>`).join('');
        div.querySelectorAll('.sms-btn').forEach(btn => { btn.textContent = 'WhatsApp'; });
    } catch (e) {
        div.innerHTML = `<div class="error">Error: ${e.message}</div>`;
    }
}

// ─────────── Monthly Fee Collection ───────────
function formatReminderStage(stage) {
    const labels = {
        none: 'No reminder sent',
        first: 'First sent',
        second: 'Second sent',
        final: 'Final sent'
    };
    return labels[stage] || stage || 'No reminder sent';
}

async function renewBooking(bookingId) {
    try {
        const bookingResp = await fetch(`/bookings/${bookingId}`, { headers: authHeaders() });
        const booking = await handleResponse(bookingResp);
        const missing = getMissingRenewFields(booking);
        if (missing.length) {
            fillBookingForm(booking);
            editingBookingId = bookingId;
            pendingRenewBookingId = bookingId;
            document.querySelector('.submit-btn').textContent = 'Update & Renew';
            document.getElementById('bookingForm').classList.add('show');
            document.getElementById('bookingResult').innerHTML = `<div class="error">Fill before renew: ${missing.join(', ')}</div>`;
            window.scrollTo({ top: 0, behavior: 'smooth' });
            return;
        }

        const amount = prompt('Enter renewal fee amount:', booking.fee_paid || '0');
        if (amount === null) return;
        const feePaid = parseFloat(amount || 0);
        if (Number.isNaN(feePaid) || feePaid <= 0) {
            alert('Please enter a valid renewal fee.');
            return;
        }
        const resp = await fetch(`/bookings/${bookingId}/renew`, {
            method: 'POST',
            headers: authHeaders(),
            body: JSON.stringify({ fee_paid: feePaid })
        });
        await handleResponse(resp);
        alert('Payment marked. The monthly cycle has restarted from today.');
        getAllBookings();
        getCompletedOneMonthBookings();
        getMonthlyCollection();
    } catch (e) {
        alert(`Error: ${e.message}`);
    }
}

async function deactivateBooking(bookingId, name, seatNumber) {
    if (!confirm(`Deactivate Seat ${seatNumber} for ${name}?`)) return;

    try {
        const resp = await fetch(`/bookings/${bookingId}/deactivate`, {
            method: 'POST',
            headers: authHeaders()
        });
        await handleResponse(resp);
        alert('Seat deactivated. It will now appear in available seats.');
        getAllBookings();
        getCompletedOneMonthBookings();
        getMonthlyCollection();
    } catch (e) {
        alert(`Error: ${e.message}`);
    }
}

async function getMonthlyCollection() {
    const div = document.getElementById('monthlyCollectionResult');
    if (!div) return;
    try {
        const resp = await fetch('/monthly-collection/', { headers: authHeaders() });
        const data = await handleResponse(resp);
        if (!data.length) { div.innerHTML = '<div>No data yet.</div>'; return; }
        const total = data.reduce((s, r) => s + r.total_fee, 0);
        div.innerHTML = `
            <table class="monthly-table">
                <thead><tr><th>Month</th><th>Admissions</th><th>Fee Collected</th></tr></thead>
                <tbody>
                    ${data.map(r => `<tr><td>${r.month}</td><td>${r.count}</td><td>${formatFee(r.total_fee)}</td></tr>`).join('')}
                    <tr class="total-row"><td colspan="2">Grand Total</td><td>${formatFee(total)}</td></tr>
                </tbody>
            </table>`;
    } catch (e) {
        div.innerHTML = `<div class="error">Error: ${e.message}</div>`;
    }
}

// ─────────── Delete Booking ───────────
async function deleteBooking(bookingId) {
    if (!confirm('Are you sure you want to cancel this booking?')) return;
    try {
        const resp = await fetch(`/bookings/${bookingId}`, { method: 'DELETE', headers: authHeaders() });
        await handleResponse(resp);
        getAllBookings();
        getCompletedOneMonthBookings();
        getMonthlyCollection();
    } catch (e) {
        alert(`Error: ${e.message}`);
    }
}

// ─────────── Edit Booking ───────────
async function editBooking(bookingId) {
    try {
        const resp = await fetch(`/bookings/${bookingId}`, { headers: authHeaders() });
        const b = await handleResponse(resp);
        fillBookingForm(b);
        document.querySelector('.submit-btn').textContent = 'Update Booking';
        editingBookingId = bookingId;
        pendingRenewBookingId = null;
        document.getElementById('bookingForm').classList.add('show');
        window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (e) {
        alert(`Error: ${e.message}`);
    }
}

// ─────────── Seat Details ───────────
async function checkSeatDetails() {
    const seatNumber = document.getElementById('seatDetailsNumber').value;
    const div = document.getElementById('seatDetailsResult');
    if (!seatNumber) { div.innerHTML = '<div class="error">Enter a seat number.</div>'; return; }
    try {
        const resp = await fetch('/seat-details/', { method: 'POST', headers: authHeaders(), body: JSON.stringify({ seat_number: parseInt(seatNumber) }) });
        const data = await handleResponse(resp);
        if (!data.length) {
            div.innerHTML = `<div class="success">Seat ${seatNumber} is available for booking.</div>`;
        } else {
            div.innerHTML = `<div class="seat-bookings"><h3>Bookings for Seat ${seatNumber}</h3>` +
                data.map(b => `
                    <div class="booking-item"><div class="booking-info">
                        <div><strong>Name:</strong> ${b.name}</div>
                        <div><strong>Father:</strong> ${b.father_name}</div>
                        <div><strong>Mobile:</strong> ${b.mobile}</div>
                        <div><strong>Address:</strong> ${b.address}</div>
                        <div><strong>Time:</strong> ${formatTime(b.start_time)} – ${formatTime(b.end_time)}</div>
                        <div><strong>Admission:</strong> ${formatDate(b.admission_date)}</div>
                        <div>💰 <strong>Fee Paid:</strong> <span class="fee-badge">${formatFee(b.fee_paid)}</span></div>
                        <button class="edit-btn" onclick="editBooking('${b.id}')">Edit</button>
                        <button class="delete-btn" onclick="deleteBooking('${b.id}')">Delete</button>
                    </div></div>`).join('') + '</div>';
        }
    } catch (e) {
        div.innerHTML = `<div class="error">Error: ${e.message}</div>`;
    }
}

// ─────────── Init ───────────
document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.auto-sms-btn').forEach(btn => { btn.textContent = 'Send All SMS'; });
    document.querySelectorAll('.dropdown-content').forEach(d => d.classList.remove('show'));
    if (document.getElementById('allBookingsResult')) {
        authCheckPromise.then(isAuthenticated => {
            if (!isAuthenticated) return;
            getAllBookings();
            getCompletedOneMonthBookings();
            getMonthlyCollection();
            setInterval(() => { getAllBookings(); getCompletedOneMonthBookings(); getMonthlyCollection(); }, 300000);
        });
    }
});
