// In-memory help desk ticket store used by the client portal prototype.

export function createStore() {
  const tickets = [];
  let nextId = 1;

  function find(id) {
    const ticket = tickets.find((t) => t.id === id);
    if (!ticket) throw new Error(`No ticket with id ${id}`);
    return ticket;
  }

  return {
    // Adds a ticket and returns a copy of it.
    add({ title, priority = 'normal', createdAt }) {
      if (typeof title !== 'string' || title.trim() === '') {
        throw new TypeError('title is required');
      }
      const ticket = {
        id: nextId++,
        title: title.trim(),
        priority,
        status: 'open',
        createdAt,
        closedAt: null,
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

    // Lists copies in the order they were added. Optional filter by status.
    list({ status } = {}) {
      return tickets
        .filter((t) => (status ? t.status === status : true))
        .map((t) => ({ ...t }));
    },
  };
}
