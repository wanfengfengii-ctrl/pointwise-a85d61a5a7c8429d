from review.issue import read_review_issue
from review.receipts import find_receipt, store_receipt
from studio_contract import conflict, identifier, invalid


def return_review(db, review_id, decision):
    identifier(review_id, 'review_id')
    if decision not in ('pass', 'fail'):
        raise invalid('decision must be pass or fail')
    existing = find_receipt(db, review_id)
    if existing is not None:
        if existing.decision != decision:
            raise conflict('The completed review has a different decision')
        return {'result': 'replayed', 'receipt': existing.to_dict()}
    issue = read_review_issue(db, review_id)
    receipt = store_receipt(db, issue, decision)
    return {'result': 'recorded', 'receipt': receipt.to_dict()}
