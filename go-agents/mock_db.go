// file: go-agents/mock_db.go
package main

import (
	"context"
	"fmt"
)

type MockQuerier struct {
	RoutingRules   map[string]string // key: "companyOgrn:docType", value: executorID
	FirstExecutors map[string]string // key: "companyOgrn:role", value: executorID
	PositionUsers  map[string]string // key: "companyOgrn:position", value: executorID

	GetRoutingRuleFunc   func(ctx context.Context, companyOgrn, docType string) (string, error)
	GetExecutorByRoleFunc func(ctx context.Context, companyOgrn, role string) (string, error)
}

func (m *MockQuerier) GetRoutingRule(ctx context.Context, companyOgrn string, docType string) (string, error) {
	if m.GetRoutingRuleFunc != nil {
		return m.GetRoutingRuleFunc(ctx, companyOgrn, docType)
	}
	key := companyOgrn + ":" + docType
	if id, ok := m.RoutingRules[key]; ok {
		return id, nil
	}
	return "", nil
}

func (m *MockQuerier) GetFirstExecutorByRole(ctx context.Context, companyOgrn string, role string) (string, error) {
	if m.GetExecutorByRoleFunc != nil {
		return m.GetExecutorByRoleFunc(ctx, companyOgrn, role)
	}
	key := companyOgrn + ":" + role
	if id, ok := m.FirstExecutors[key]; ok {
		return id, nil
	}
	return "", fmt.Errorf("no executor found for company %s with role %s", companyOgrn, role)
}

func (m *MockQuerier) Close() {}
