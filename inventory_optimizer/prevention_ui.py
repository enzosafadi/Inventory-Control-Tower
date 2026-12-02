"""Session-local planning workspace; no purchasing or approval authority."""
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

import pandas as pd
import streamlit as st

from .prevention import evaluate_proposal


def render_prevention(analyzed, currency):
    st.subheader('Stockout Prevention Center')
    st.caption('Planning simulation · no ERP writeback · review records last only for this browser session')
    scope = hashlib.sha256(analyzed.to_csv(index=False).encode()).hexdigest()[:16]
    key = 'prevention_' + scope
    state = st.session_state.setdefault(key, {'proposals': [], 'events': []})
    queue = analyzed.loc[
        (analyzed.avg_daily_demand > 0)
        & ((analyzed.days_of_supply <= analyzed.lead_time_days) | (analyzed.recommended_order_qty > 0))
    ].sort_values(['days_of_supply', 'priority_score'], ascending=[True, False])
    a, b, c = st.columns(3)
    a.metric('Items requiring review', len(queue))
    b.metric('Pending proposals', sum(p['status'] == 'Pending review' for p in state['proposals']))
    c.metric('Review records', len(state['events']))
    if queue.empty:
        st.info('No items require replenishment review for this snapshot.')
        return
    left, right = st.columns([1.1, 1])
    with left:
        st.markdown('### Risk queue')
        st.dataframe(queue[['sku', 'product_name', 'available_stock', 'days_of_supply', 'lead_time_days', 'units_on_order', 'recommended_order_qty']], hide_index=True, width='stretch')
        sku = st.selectbox('Inspect item', queue.sku.tolist(), key=key+'_sku')
        item = queue.set_index('sku').loc[sku]
        st.write(f"**{item['product_name']}** · Supplier: {item.get('supplier', 'Unspecified')}")
        st.info(f"Available stock covers {item['days_of_supply']:.1f} days. Supplier lead time is {item['lead_time_days']:.1f} days.")
        if item['units_on_order'] > 0:
            st.warning('Open inbound quantity has no confirmed arrival date. It is excluded from this timeline; reconcile existing orders before requesting more.')
    with right:
        st.markdown('### Replenishment proposal')
        item_key = key+'_'+sku
        qty = st.number_input('Quantity (whole units)', min_value=1, value=max(1, int(item['recommended_order_qty'])), step=1, key=item_key+'_qty')
        arrival = st.number_input('Assumed arrival in days', min_value=0.0, value=float(item['lead_time_days']), step=1.0, key=item_key+'_arrival')
        freight = st.number_input('Additional freight cost', min_value=0.0, value=0.0, key=item_key+'_freight')
        proposal = evaluate_proposal(item, qty, arrival, freight)
        st.metric('Proposed total cost', f"{currency} {proposal['purchase_cost']:,.2f}")
        st.write(f"Unfilled demand before arrival: **{proposal['unfilled_units_before_arrival']:,.1f} units**")
        cover = proposal['cover_after_arrival']
        st.write('Cover after arrival: **'+ (f'{cover:.1f} days' if cover is not None else 'No demand')+'**')
        if proposal['prevents_gap']:
            st.success('Scenario maintains nonnegative stock until arrival.')
        else:
            st.warning('Arrival is too late to prevent a shortage. Compare an earlier delivery scenario.')
        note = st.text_area('Planner rationale', key=item_key+'_note')
        st.caption('Deterministic scenario using constant demand. Negative balances represent unfilled demand carried forward. Delivery timing is a planner assumption.')
        save, submit = st.columns(2)
        action = None
        if save.button('Save draft', key=item_key+'_save'):
            action = 'Draft'
        if submit.button('Submit for review', type='primary', key=item_key+'_submit'):
            action = 'Pending review'
        if action:
            candidate = dict(proposal, sku=sku, currency=currency, rationale=note.strip(), status=action)
            signature = hashlib.sha256(json.dumps(candidate, sort_keys=True).encode()).hexdigest()
            if action == 'Pending review' and not note.strip():
                st.error('Add a planner rationale before submitting.')
            elif any(p['signature'] == signature for p in state['proposals']):
                st.info('This exact proposal is already recorded.')
            else:
                record = dict(candidate, id=str(uuid4())[:8], signature=signature, created_at=datetime.now(timezone.utc).isoformat())
                state['proposals'].append(record)
                state['events'].append({'proposal': record['id'], 'event': action, 'time_utc': record['created_at']})
                st.rerun()
    horizon = min(365, max(14, int(arrival)+7))
    days = sorted(set(list(range(horizon+1)) + ([float(arrival)] if arrival <= horizon else [])))
    available = float(item['current_stock'] - item['committed_stock'])
    demand = float(item['avg_daily_demand'])
    timeline = pd.DataFrame({'Day': days, 'Without proposal': [available-demand*d for d in days], 'With proposal': [available-demand*d+(qty if d >= arrival else 0) for d in days]})
    st.markdown('### Projected net balance')
    st.caption('Below zero = unfilled demand. Chart shows at most 365 days; open inbound orders excluded.')
    st.line_chart(timeline.set_index('Day'))
    st.markdown('### Proposal register and audit events')
    st.caption('Pending review is a planning status, not an authorized manager approval. Export before closing. Transfers require warehouse-level stock and are not enabled.')
    if state['proposals']:
        st.dataframe(pd.DataFrame(state['proposals']).drop(columns='signature'), hide_index=True, width='stretch')
        st.download_button('Export proposals and audit events', json.dumps(state, indent=2), 'inventory_planning_records.json', 'application/json')
    else:
        st.info('No proposals recorded for this source snapshot.')
