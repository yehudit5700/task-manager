
import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

export interface Task {
  id: number;
  title: string;
  description: string | null;
  status: string;
  priority: string;
  user_id: number | null;
  project_id: number | null;
}

export interface Project {
  id: number;
  name: string;
  description: string | null;
  owner_id: number | null;
}

@Injectable({
  providedIn: 'root'
})
export class DashboardData {

  private apiUrl = 'http://127.0.0.1:8000';

  constructor(private http: HttpClient) {}

  getTasks(): Observable<Task[]> {
    return this.http.get<Task[]>(`${this.apiUrl}/tasks`);
  }

  getProjects(): Observable<Project[]> {
    return this.http.get<Project[]>(`${this.apiUrl}/projects`);
  }
}
