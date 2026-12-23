// In-memory help desk ticket store used by the client portal prototype.

const SLA_HOURS = { urgent: 4, high: 8, normal: 24, low: 72 };
const PRIORITY_ORDER = { urgent: 0, high: 1, normal: 2, low: 3 };

function parseIso(value, label) {
  const ms = typeof value === 'string' ? Date.parse(value) : NaN;
  if (Number.isNaN(ms)) throw new TypeError(`${label} must be a valid ISO date string`);
  return ms;
}

export function createStore() {
  const tickets = [];
  let nextId = 1;

  function find(id) {
    const ticket = tickets.find((t) => t.id === id);
    if (!ticket) throw new Error(`No ticket with id ${id}`);
    return ticket;
  }

  const byDue = (a, b) => Date.parse(a.dueAt) - Date.parse(b.dueAt);

  return {
    // Adds a ticket and returns a copy of it.
    add({ title, priority = 'normal', createdAt }) {
      if (typeof title !== 'string' || title.trim() === '') {
        throw new TypeError('title is required');
      }
      if (!Object.hasOwn(SLA_HOURS, priority)) {
        throw new TypeError(`unknown priority: ${priority}`);
      }
      const createdMs = parseIso(createdAt, 'createdAt');
      const ticket = {
        id: nextId++,
        title: title.trim(),
        priority,
        status: 'open',
        createdAt,
        closedAt: null,
        dueAt: new Date(createdMs + SLA_HOURS[priority] * 3600000).toISOString(),
      };
      tickets.push(ticket);
      return { ...ticket };
    },

    // Returns a copy, so callers cannot change the stored ticket.
    get(id) {
      return { ...find(id) };
    },

    close(id, closedAt) {
      const ticket = find(id);
      ticket.status = 'closed';
      ticket.closedAt = closedAt;
      return { ...ticket };
    },

    // Lists copies. Optional filter by status, optional sort by 'priority' or 'dueAt'.
    list({ status, sortBy } = {}) {
      const result = tickets
        .filter((t) => (status ? t.status === status : true))
        .map((t) => ({ ...t }));
      if (sortBy === undefined) return result;
      if (sortBy === 'priority') {
        return result.sort(
          (a, b) =>
            PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority] ||
            Date.parse(a.createdAt) - Date.parse(b.createdAt),
        );
      }
      if (sortBy === 'dueAt') return result.sort(byDue);
      throw new TypeError(`unknown sortBy: ${sortBy}`);
    },

    // Open tickets whose due time has passed, earliest due first.
    overdue(now) {
      const nowMs = parseIso(now, 'now');
      return tickets
        .filter((t) => t.status === 'open' && Date.parse(t.dueAt) < nowMs)
        .map((t) => ({ ...t }))
        .sort(byDue);
    },

    stats() {
      const byPriority = { low: 0, normal: 0, high: 0, urgent: 0 };
      let open = 0;
      let closed = 0;
      for (const t of tickets) {
        if (t.status === 'open') {
          open += 1;
          byPriority[t.priority] += 1;
        } else {
          closed += 1;
        }
      }
      return { open, closed, byPriority };
    },
  };
}
