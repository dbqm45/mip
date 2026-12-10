"""UI journeys of Angular frontends in two versions: the forms read depend on the version in package.json."""

from pathlib import Path

import pytest

from mip.services import angular_ui, frontend_stack
from tests.test_codeowners import SAMPLES

API = "/api/v1"


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text.strip() + "\n", encoding="utf-8")
    return root


# ---------------------------------------------------------------- Angular 12: modules, lazy import(), constructor injection, templates
B_FILES = {
    "package.json": '{"name": "ebo", "dependencies": {"@angular/core": "~12.2.0", "@angular/router": "~12.2.0"}}',
    "src/app/app-routing.module.ts": """
import { NgModule } from '@angular/core';
import { RouterModule, Routes } from '@angular/router';
const routes: Routes = [
  { path: 'customers', loadChildren: () => import('./customers/customers.module').then(m => m.CustomersModule) },
  { path: '', redirectTo: 'customers', pathMatch: 'full' },
];
@NgModule({ imports: [RouterModule.forRoot(routes)], exports: [RouterModule] })
export class AppRoutingModule {}
""",
    "src/app/customers/customers-routing.module.ts": """
import { NgModule } from '@angular/core';
import { RouterModule, Routes } from '@angular/router';
const routes: Routes = [
  { path: '', component: CustomerListComponent },
  { path: ':id', component: CustomerDetailsComponent, children: [
      { path: 'edit', component: CustomerEditComponent },
      { path: 'history', component: CustomerHistoryComponent },
  ] },
];
@NgModule({ imports: [RouterModule.forChild(routes)], exports: [RouterModule] })
export class CustomersRoutingModule {}
""",
    "src/app/customers/customers.module.ts": """
@NgModule({ declarations: [CustomerListComponent], imports: [CustomersRoutingModule] })
export class CustomersModule {}
""",
    "src/app/customers/customer.service.ts": """
@Injectable({ providedIn: 'root' })
export class CustomerService {
  constructor(private http: HttpClient) {}
  getAll() { return this.http.get<Customer[]>('/api/customers'); }
  get(id: number) { return this.http.get<Customer>(`/api/customers/${id}`); }
  update(id: number, c: Customer) { return this.http.put(`/api/customers/${id}`, c); }
  history(id: number) { return this.http.get(`/api/customers/${id}/history`); }
  export() { return this.http.post('/api/customers/export', {}); }
}
""",
    "src/app/customers/customer-list.component.ts": """
@Component({ selector: 'app-customer-list', templateUrl: './customer-list.component.html' })
export class CustomerListComponent {
  constructor(private customerService: CustomerService) {}
  ngOnInit() { this.customerService.getAll().subscribe(); }
  export() { this.customerService.export().subscribe(); }
}
""",
    "src/app/customers/customer-list.component.html": """<a *ngFor="let c of customers" [routerLink]="['/customers', c.id]">{{ c.name }}</a>""",
    "src/app/customers/customer-details.component.ts": """
@Component({ selector: 'app-customer-details', templateUrl: './customer-details.component.html' })
export class CustomerDetailsComponent {
  constructor(private customerService: CustomerService) {}
  ngOnInit() { this.customerService.get(1).subscribe(); }
}
""",
    "src/app/customers/customer-details.component.html": """
<a routerLink="edit">Edit</a>
<a [routerLink]="['history']">Change history</a>
<a routerLink="/customers">Back</a>
""",
    "src/app/customers/customer-edit.component.ts": """
@Component({ selector: 'app-customer-edit', template: '<form></form>' })
export class CustomerEditComponent {
  constructor(private customerService: CustomerService, private router: Router) {}
  save(id: number) { this.customerService.update(id, {}).subscribe(() => this.router.navigate(['/customers', id])); }
}
""",
    "src/app/customers/customer-history.component.ts": """
@Component({ selector: 'app-customer-history', templateUrl: './customer-history.component.html' })
export class CustomerHistoryComponent {
  constructor(private customerService: CustomerService) {}
  ngOnInit() { this.customerService.history(1).subscribe(); }
}
""",
    "src/app/customers/customer-history.component.html": """<a routerLink="..">Back to the customer</a>""",
}

# ---------------------------------------------------------------- Angular 17: standalone components, loadComponent, inject()
A_FILES = {
    "package.json": '{"name": "eva", "dependencies": {"@angular/core": "^17.1.0", "@angular/router": "^17.1.0"}}',
    "src/app/app.routes.ts": """
import { Routes } from '@angular/router';
export const routes: Routes = [
  { path: 'accounts', loadComponent: () => import('./accounts/account-list.component').then(m => m.AccountListComponent) },
  { path: 'accounts/:accountId', loadComponent: () => import('./accounts/account-details.component').then(m => m.AccountDetailsComponent) },
  { path: 'accounts/:accountId/edit', loadComponent: () => import('./accounts/account-edit.component').then(m => m.AccountEditComponent) },
];
""",
    "src/app/accounts/account.service.ts": """
@Injectable({ providedIn: 'root' })
export class AccountService {
  private http = inject(HttpClient);
  getAll() { return this.http.get<Account[]>(`${environment.apiUrl}/api/v2/accounts`); }
  get(id: number) { return this.http.get<Account>(`${environment.apiUrl}/api/v2/accounts/${id}`); }
  update(id: number, a: Account) { return this.http.put(`${environment.apiUrl}/api/v2/accounts/${id}`, a); }
}
""",
    "src/app/accounts/account-list.component.ts": """
@Component({ standalone: true, imports: [RouterLink], templateUrl: './account-list.component.html' })
export class AccountListComponent {
  private accounts = inject(AccountService);
  list = this.accounts.getAll();
}
""",
    "src/app/accounts/account-list.component.html": """<a *ngFor="let a of list | async" [routerLink]="['/accounts', a.accountId]">{{ a.name }}</a>""",
    "src/app/accounts/account-details.component.ts": """
@Component({ standalone: true, imports: [RouterLink], templateUrl: './account-details.component.html' })
export class AccountDetailsComponent {
  private accounts = inject(AccountService);
  account = this.accounts.get(1);
}
""",
    "src/app/accounts/account-details.component.html": """
<a [routerLink]="['edit']">Edit</a>
<a routerLink="/accounts">Back</a>
""",
    "src/app/accounts/account-edit.component.ts": """
@Component({ standalone: true, template: '<form></form>' })
export class AccountEditComponent {
  private accounts = inject(AccountService);
  private router = inject(Router);
  save(id: number) { this.accounts.update(id, {} as Account).subscribe(() => this.router.navigate(['/accounts', id])); }
}
""",
}


@pytest.fixture
def angular_project(client, tmp_path):
    b, a = _write(tmp_path / "ebo-frontend", B_FILES), _write(tmp_path / "eva-frontend", A_FILES)
    p = client.post(f"{API}/projects", json={"name": "Two Angulars"}).json()
    apps = {}
    for role, back, front in (("SOURCE", SAMPLES / "app-b" / "customer-service", b), ("TARGET", SAMPLES / "app-a" / "account-service", a)):
        app = client.post(f"{API}/projects/{p['id']}/applications", json={"name": role, "role": role}).json()
        client.post(f"{API}/applications/{app['id']}/repositories", json={"name": f"{role.lower()}-backend", "provider_url": str(back), "kind": "BACKEND"})
        client.post(f"{API}/applications/{app['id']}/repositories", json={"name": f"{role.lower()}-frontend", "provider_url": str(front), "kind": "FRONTEND"})
        apps[role] = app
    r = client.post(f"{API}/projects/{p['id']}/analyses", json={"source_application_id": apps["SOURCE"]["id"], "target_application_id": apps["TARGET"]["id"]})
    assert r.status_code == 202, r.text
    return {"project": p, "apps": apps}


def _journeys(client, ap):
    return client.get(f"{API}/projects/{ap['project']['id']}/ui-journeys").json()


def test_the_version_is_read_from_package_json_and_said(client, angular_project):
    j = _journeys(client, angular_project)
    assert any(s.startswith("Angular 12 (from package.json, ~12.2.0)") and "lazy modules with import()" in s for s in j["source"]["stack"])
    assert any(s.startswith("Angular 17 (from package.json, ^17.1.0)") and "standalone components" in s for s in j["target"]["stack"])


def test_lazy_nested_routes_get_the_whole_path_in_angular_12(client, angular_project):
    paths = {s["path"] for s in _journeys(client, angular_project)["source"]["screens"]}
    assert paths == {"/customers", "/customers/:id", "/customers/:id/edit", "/customers/:id/history"}


def test_a_user_reaches_what_the_services_call_through_the_templates_and_constructor_injection(client, angular_project):
    ops = _journeys(client, angular_project)["source"]["operations"]
    assert ops["customer.list"]["journey"] == ["/customers"] and ops["customer.export"]["steps"] == 0
    assert ops["customer.details"]["journey"] == ["/customers", "/customers/:id"]
    assert ops["customer.update"]["journey"] == ["/customers", "/customers/:id", "/customers/:id/edit"]   # routerLink="edit": relative to the screen
    assert ops["customer.history"]["steps"] == 2                                                      # [routerLink]="['history']"
    screens = {s["path"]: s for s in _journeys(client, angular_project)["source"]["screens"]}
    assert {c["via"] for c in screens["/customers"]["calls"]} == {"CustomerService.getAll", "CustomerService.export"}
    assert "/customers/:id" in screens["/customers/:id/history"]["links"]   # routerLink="..": one level up


def test_standalone_components_and_inject_in_angular_17(client, angular_project):
    side = _journeys(client, angular_project)["target"]
    assert {s["path"] for s in side["screens"]} == {"/accounts", "/accounts/:accountId", "/accounts/:accountId/edit"}
    ops = side["operations"]
    assert ops["account.list"]["steps"] == 0 and ops["account.details"]["steps"] == 1 and ops["account.update"]["steps"] == 2
    assert "account.history" not in ops  # no screen of A leads to the history


def test_the_two_versions_are_compared_by_what_a_user_reaches(client, angular_project):
    j = _journeys(client, angular_project)
    by = {c["feature_key"]: c for c in j["compare"]}
    assert by["customer.history"]["verdict"] == "NOT_REACHED" and by["customer.history"]["targets"] == ["account.history"]
    for key in ("customer.list", "customer.details", "customer.update"):
        assert by[key]["verdict"] == "REACHED" and by[key]["source_steps"] == by[key]["target_steps"]
    assert j["followed"] is True


# ---------------------------------------------------------------- what depends on the version

LAZY_STRING = "const routes: Routes = [ { path: 'customers', loadChildren: './customers/customers.module#CustomersModule' } ];"
LAZY_IMPORT = "const routes: Routes = [ { path: 'customers', loadChildren: () => import('./customers/customers.module').then(m => m.CustomersModule) } ];"
STANDALONE = "export const routes: Routes = [ { path: 'a', loadComponent: () => import('./a.component').then(m => m.AComponent) } ];"


def _stack(version):
    return frontend_stack.Stack(".", "angular", version, frontend_stack._major(version))


def _routes(text, version):
    return angular_ui.route_artifacts("src/app/app-routing.module.ts", text, None, frontend_stack.rules_for(_stack(version)))


@pytest.mark.parametrize("text, version, lazy", [
    (LAZY_STRING, "^7.2.0", "./customers/customers.module"), (LAZY_STRING, "~12.0.0", None),
    (LAZY_IMPORT, "~12.0.0", "./customers/customers.module"), (LAZY_IMPORT, "^7.2.0", None),
    (LAZY_STRING, None, "./customers/customers.module"), (LAZY_IMPORT, None, "./customers/customers.module"),
])
def test_the_form_of_a_lazy_module_read_is_the_one_of_the_version(text, version, lazy):
    got = [a.extra["lazy"] for a in _routes(text, version) if a.kind == "route_lazy"]
    assert got == ([lazy] if lazy else [])


@pytest.mark.parametrize("version, found", [("^17.0.0", ["AComponent"]), ("~13.1.0", []), (None, ["AComponent"])])
def test_a_standalone_route_is_read_from_angular_14(version, found):
    assert [a.component for a in _routes(STANDALONE, version) if a.kind == "route"] == found


@pytest.mark.parametrize("spec, major", [("^15.2.0", 15), ("~12.2.3", 12), (">=14 <16", 14), ("15.x", 15), ("latest", None), (None, None)])
def test_the_major_version_of_a_range(spec, major):
    assert frontend_stack._major(spec) == major


def test_a_package_json_without_angular_says_what_it_is(tmp_path):
    for deps, fw in (({"@angular/core": "^8.0.0"}, "angular"), ({"angular": "1.8.2"}, "angularjs"), ({"react": "^18"}, "react"), ({"left-pad": "1"}, "other")):
        (tmp_path / "package.json").write_text('{"dependencies": %s}' % __import__("json").dumps(deps))
        assert frontend_stack.read_manifest(tmp_path / "package.json", ".").framework == fw
    (tmp_path / "package.json").write_text("{ not json")
    assert frontend_stack.read_manifest(tmp_path / "package.json", ".") is None


def test_the_nearest_package_json_governs_a_file():
    stacks = [_stack("^12.0.0"), frontend_stack.Stack("apps/eva", "angular", "^17.0.0", 17)]
    assert frontend_stack.stack_for(stacks, "apps/eva/src/app.ts").major == 17
    assert frontend_stack.stack_for(stacks, "src/app.ts").major == 12
    assert frontend_stack.stack_for([], "src/app.ts") is None


def test_a_link_in_a_template_in_each_form():
    got = {(p, rel) for _, p, rel in angular_ui.template_links(
        '<a routerLink="/customers/{{ c.id }}">a</a> <a [routerLink]="[\'/customers\', c.id, \'edit\']">b</a>'
        ' <a routerLink="edit">c</a> <a [routerLink]="[\'..\']">d</a> <a [routerLink]="target">e</a> <a href="/orders">f</a> <a href="/api/x">g</a>')}
    assert got == {("/customers/{}", False), ("/customers/{}/edit", False), ("edit", True), ("..", True), ("/orders", False)}
